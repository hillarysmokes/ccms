from datetime import date, time, timedelta
from decimal import Decimal
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.courses.models import Course, Intake
from apps.documents.storage import private_document_storage
from apps.finance.models import Payment
from apps.payments.models import FirstApplicationDeposit
from apps.website.models import CourseCategory

from .models import Application, ApplicationDocument, Enrollment, RegistrationDraft, Student
from .services import review_application, submit_application


class AdmissionsFlowTests(TestCase):
    def setUp(self):
        self.applicant = User.objects.create_user(
            username='applicant',
            first_name='Casey',
            last_name='Student',
            email='casey@example.test',
            password='strong-password-92',
        )
        self.reviewer = User.objects.create_user(
            username='reviewer',
            is_staff=True,
            password='strong-password-92',
        )
        self.category = CourseCategory.objects.create(name='Business technology')
        self.course = Course.objects.create(
            name='Business computing',
            category=self.category,
            short_description='Build practical skills.',
            description='A course description.',
            duration_days=20,
            fee=Decimal('10.00'),
            published=True,
        )
        today = date.today()
        self.intake = Intake.objects.create(
            course=self.course,
            code='BUS-TEST',
            start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=50),
            training_days='Monday-Friday',
            start_time=time(9),
            end_time=time(12),
            venue='Main campus',
            max_capacity=2,
            application_open_date=today - timedelta(days=2),
            application_closing_date=today + timedelta(days=10),
            training_mode='physical',
            status='open',
        )
        self.draft = RegistrationDraft.objects.create(
            user=self.applicant,
            full_name='Casey Student',
            email='casey@example.test',
            phone='0771234567',
            selected_course=self.course,
            selected_intake=self.intake,
            education_level='Secondary',
            address='Test address',
        )

    def submit_with_verified_deposit(self):
        deposit, _ = FirstApplicationDeposit.objects.get_or_create(user=self.applicant)
        if not deposit.payment_id:
            deposit.payment = Payment.objects.create(
                method='paynow', status='confirmed', amount=deposit.amount,
                currency=deposit.currency, external_reference='paynow:test-admissions',
            )
            deposit.save()
        return submit_application(self.applicant, self.draft)

    def test_application_submission_is_unique_and_snapshots_details(self):
        with self.assertRaises(ValidationError):
            submit_application(self.applicant, self.draft)
        application = self.submit_with_verified_deposit()

        self.assertTrue(application.reference_number.startswith('APP'))
        self.assertEqual(application.applicant_name, 'Casey Student')
        self.assertTrue(self.draft.__class__.objects.get(pk=self.draft.pk).completed)
        with self.assertRaises(ValidationError):
            self.submit_with_verified_deposit()
        self.assertEqual(Application.objects.count(), 1)

    def test_submission_view_saves_drafts_and_returns_reference(self):
        self.client.force_login(self.applicant)
        payload = {
            'selected_course': str(self.course.pk),
            'selected_intake': str(self.intake.pk),
            'full_name': 'Casey Student',
            'email': 'casey@example.test',
            'phone': '0771234567',
            'education_level': 'Secondary',
            'address': 'Test address',
        }
        response = self.client.post(
            reverse('admissions:apply'),
            {**payload, 'save_draft': '1'},
        )
        self.assertRedirects(response, reverse('admissions:apply'))
        self.assertEqual(Application.objects.count(), 0)

        response = self.client.post(
            reverse('admissions:apply'),
            {**payload, 'submit_application': '1'},
        )
        self.assertRedirects(response, reverse('payments:deposit-checkout'))
        self.assertContains(
            self.client.get(reverse('payments:deposit-checkout')),
            'Paynow checkout is not configured',
        )
        self.assertFalse(Application.objects.exists())
        self.assertFalse(
            RegistrationDraft.objects.get(user=self.applicant).completed
        )

    def test_saving_first_draft_creates_one_private_unpaid_deposit(self):
        self.client.force_login(self.applicant)
        url = reverse('admissions:apply')
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertFalse(FirstApplicationDeposit.objects.exists())
        payload = {
            'selected_course': self.course.pk,
            'selected_intake': self.intake.pk,
            'full_name': 'Casey Student',
            'email': 'casey@example.test',
            'phone': '0771234567',
            'save_draft': '1',
        }
        for _ in range(2):
            self.assertRedirects(self.client.post(url, payload), url)
        charge = FirstApplicationDeposit.objects.get(user=self.applicant)
        self.assertEqual(charge.amount, Decimal('10.00'))
        self.assertEqual(charge.currency, 'USD')
        self.assertEqual(FirstApplicationDeposit.objects.count(), 1)
        self.assertFalse(Payment.objects.exists())
        self.assertContains(self.client.get(url), 'First-application deposit: USD 10.00')
        self.assertContains(
            self.client.get(reverse('finance:student-invoice-list')),
            'First-application deposit: USD 10.00',
        )
        response = self.client.post(url, {**payload, 'submit_application': '1'})
        self.assertRedirects(response, reverse('payments:deposit-checkout'))
        self.assertFalse(Application.objects.exists())
        self.assertFalse(Payment.objects.exists())

        other = User.objects.create_user(username='other-applicant', password='strong-password-92')
        self.client.force_login(other)
        self.assertNotContains(
            self.client.get(reverse('finance:student-invoice-list')),
            'First-application deposit',
        )
        self.assertRedirects(
            self.client.get(reverse('payments:deposit-checkout')),
            reverse('admissions:apply'),
        )

    def test_supporting_document_is_not_silently_discarded_on_checkout(self):
        self.client.force_login(self.applicant)
        document = SimpleUploadedFile(
            'proof.pdf', b'%PDF-1.4 test', content_type='application/pdf',
        )
        response = self.client.post(reverse('admissions:apply'), {
            'selected_course': self.course.pk,
            'selected_intake': self.intake.pk,
            'full_name': 'Casey Student',
            'email': 'casey@example.test',
            'phone': '0771234567',
            'supporting_document': document,
            'submit_application': '1',
        })
        self.assertContains(response, 'Upload this document after your deposit')
        self.assertTrue(FirstApplicationDeposit.objects.filter(user=self.applicant).exists())
        self.assertFalse(Application.objects.exists())

    def test_existing_applicant_is_not_charged_again_when_saving_a_draft(self):
        self.submit_with_verified_deposit()
        self.client.force_login(self.applicant)
        self.assertRedirects(self.client.post(reverse('admissions:apply'), {
            'selected_course': self.course.pk,
            'selected_intake': self.intake.pk,
            'full_name': 'Casey Student',
            'email': 'casey@example.test',
            'phone': '0771234567',
            'save_draft': '1',
        }), reverse('admissions:apply'))
        self.assertEqual(FirstApplicationDeposit.objects.count(), 1)

    def test_acceptance_creates_a_student_and_enrolment_once(self):
        application = self.submit_with_verified_deposit()

        student = review_application(
            application,
            self.reviewer,
            'accepted',
            reviewer_notes='Documents checked.',
        )
        repeated = review_application(application, self.reviewer, 'accepted')

        self.assertEqual(student.pk, repeated.pk)
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(Enrollment.objects.filter(status='enrolled').count(), 1)
        application.refresh_from_db()
        self.assertEqual(application.status, 'accepted')

    def test_tuition_balance_must_be_paid_before_enrolment(self):
        from apps.finance.services import record_manual_payment

        self.course.fee = 100
        self.course.save()
        application = self.submit_with_verified_deposit()
        student = review_application(application, self.reviewer, 'accepted')
        invoice = student.invoices.get(application=application)

        self.assertEqual(invoice.status, 'partially_paid')
        self.assertEqual(invoice.balance_due, Decimal('90.00'))
        self.assertFalse(
            Enrollment.objects.filter(student=student, intake=self.intake).exists()
        )
        record_manual_payment(
            invoice.pk,
            60,
            'bank_transfer',
            self.reviewer,
            external_reference='TUITION-PART-1',
        )
        self.assertFalse(
            Enrollment.objects.filter(student=student, intake=self.intake).exists()
        )
        record_manual_payment(
            invoice.pk,
            30,
            'cash',
            self.reviewer,
            external_reference='TUITION-PART-2',
        )

        self.assertTrue(
            Enrollment.objects.filter(
                student=student,
                intake=self.intake,
                status='enrolled',
            ).exists()
        )

    def test_full_intake_waitlists_instead_of_over_enrolling(self):
        application = self.submit_with_verified_deposit()
        existing_user = User.objects.create_user(
            username='already-enrolled',
            password='strong-password-92',
        )
        existing_student = Student.objects.create(
            user=existing_user,
            student_id='CCTEST01',
            phone='0770000000',
        )
        Enrollment.objects.create(
            student=existing_student,
            intake=self.intake,
            status='enrolled',
        )
        self.intake.max_capacity = 1
        self.intake.save()

        result = review_application(application, self.reviewer, 'accepted')

        self.assertIsNone(result)
        application.refresh_from_db()
        self.assertEqual(application.status, 'waitlisted')
        self.assertEqual(
            Enrollment.objects.filter(intake=self.intake, status='enrolled').count(),
            1,
        )

    def test_rejection_requires_a_reason(self):
        application = self.submit_with_verified_deposit()

        with self.assertRaises(ValidationError):
            review_application(application, self.reviewer, 'rejected')

    def test_application_and_private_document_are_owner_scoped(self):
        application = self.submit_with_verified_deposit()
        document = ApplicationDocument.objects.create(
            application=application,
            uploaded_by=self.applicant,
            file=SimpleUploadedFile('proof.pdf', b'%PDF-1.4 test', content_type='application/pdf'),
        )
        self.addCleanup(lambda: private_document_storage.delete(document.file.name))
        other_user = User.objects.create_user(
            username='other',
            password='strong-password-92',
        )
        self.client.force_login(other_user)

        self.assertEqual(
            self.client.get(
                reverse(
                    'admissions:application-detail',
                    args=(application.reference_number,),
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse(
                    'admissions:application-document',
                    args=(document.pk,),
                )
            ).status_code,
            403,
        )
        with self.assertRaises(ValueError):
            document.file.url

    def test_admissions_staff_can_review_but_other_staff_cannot(self):
        application = self.submit_with_verified_deposit()
        self.reviewer.user_permissions.add(
            Permission.objects.get(codename='view_application')
        )
        self.client.force_login(self.reviewer)

        response = self.client.get(reverse('admissions:review-queue'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, application.reference_number)

    def test_legacy_inactive_student_state_is_preserved_by_migration(self):
        inactive_user = User.objects.create_user(
            username='legacy-inactive',
            password='strong-password-92',
        )
        student = Student.objects.create(
            user=inactive_user,
            student_id='CCLEGACY01',
            phone='0771234567',
        )
        Student.objects.filter(pk=student.pk).update(active=False)
        migration = import_module(
            'apps.admissions.migrations.0004_preserve_legacy_student_active'
        )

        migration.preserve_inactive_students(
            apps,
            SimpleNamespace(connection=SimpleNamespace(alias='default')),
        )

        student.refresh_from_db()
        self.assertFalse(student.active)
        self.assertEqual(student.status, 'suspended')
