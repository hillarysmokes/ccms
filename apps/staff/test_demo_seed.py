import os
from datetime import date
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.admissions.models import Application, Enrollment, RegistrationDraft, Student
from apps.courses.models import Course, Intake
from apps.finance.models import Invoice, Payment, PaymentAllocation
from apps.staff.management.commands.seed_demo_data import COURSES, DEMO_GROUP, USERNAME


PASSWORD = 'AnExample-DemoPass-456!'


@override_settings(DEBUG=True)
class DemoSeedTests(TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {
            'CCMS_ALLOW_DEMO_DATA': '1',
            'CCMS_DEMO_ALLOWED_DATABASE': str(connection.settings_dict['NAME']),
            'CCMS_DEMO_PASSWORD': PASSWORD,
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.today = patch('django.utils.timezone.localdate', return_value=date(2026, 12, 28))
        self.today.start()
        self.addCleanup(self.today.stop)

    def seed(self):
        output = StringIO()
        call_command('seed_demo_data', stdout=output, stderr=StringIO())
        self.assertNotIn(PASSWORD, output.getvalue())

    def test_seed_is_repeatable_and_preserves_existing_changes(self):
        self.seed()
        user = get_user_model().objects.get(username=USERNAME)
        draft = RegistrationDraft.objects.get(user=user)
        draft.address = 'An updated demo address'
        draft.save()
        self.seed()

        self.assertEqual(Course.objects.count(), 5)
        self.assertEqual(Intake.objects.count(), 20)
        self.assertEqual(RegistrationDraft.objects.count(), 1)
        draft.refresh_from_db()
        self.assertEqual(draft.address, 'An updated demo address')
        self.assertEqual(draft.selected_intake.training_mode, 'online')
        self.assertEqual(draft.selected_course.name, 'Computer Literacy')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(set(user.groups.values_list('name', flat=True)), {'Student', DEMO_GROUP})
        self.assertFalse(Student.objects.exists())
        self.assertFalse(Application.objects.exists())
        self.assertFalse(Enrollment.objects.exists())
        self.assertFalse(Invoice.objects.exists())
        self.assertFalse(Payment.objects.exists())
        self.assertFalse(PaymentAllocation.objects.exists())

        for data in COURSES:
            course = Course.objects.get(name=data['name'], published=True)
            self.assertEqual(course.fee, Decimal(data['fee']))
            self.assertEqual(course.duration_days, data['months'] * 30)
            self.assertIn(data['code'], course.description)
            for module in data['modules']:
                self.assertIn(module, course.syllabus)
            self.assertEqual(course.intakes.count(), 4)
            for intake in course.intakes.all():
                intake.full_clean()
                self.assertIn(intake.training_mode, data['modes'])

    def test_student_and_staff_can_use_existing_draft_workflow_without_payment(self):
        self.seed()
        response = self.client.get(reverse('website:course-list'))
        for data in COURSES:
            self.assertContains(response, data['name'])
        other_course = Course.objects.get(name='Web Development')
        response = self.client.get(reverse('website:course-detail', args=[other_course.slug]))
        self.assertContains(response, f"{reverse('admissions:apply')}?course={other_course.pk}")

        response = self.client.post(reverse('accounts:login'), {
            'username': USERNAME,
            'password': PASSWORD,
        })
        self.assertRedirects(response, reverse('website:home'))
        self.assertRedirects(
            self.client.get(reverse('student:dashboard')),
            reverse('admissions:application-list'),
        )
        self.assertEqual(self.client.get(reverse('finance:student-invoice-list')).status_code, 200)
        response = self.client.get(
            reverse('admissions:apply'), {'course': other_course.pk}
        )
        self.assertContains(response, 'CLY-WD002-2027-JAN-ONLINE')

        draft = RegistrationDraft.objects.get(user__username=USERNAME)
        response = self.client.get(reverse('admissions:apply'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tendai Moyo')
        payload = {
            'selected_course': draft.selected_course_id,
            'selected_intake': draft.selected_intake_id,
            'full_name': draft.full_name,
            'email': draft.email,
            'phone': draft.phone,
            'gender': draft.gender,
            'residential_area': draft.residential_area,
            'address': draft.address,
            'education_level': draft.education_level,
        }
        response = self.client.post(reverse('admissions:apply'), {**payload, 'save_draft': '1'})
        self.assertRedirects(response, reverse('admissions:apply'))
        response = self.client.post(
            reverse('admissions:apply'), {**payload, 'submit_application': '1'}
        )
        self.assertRedirects(response, reverse('payments:deposit-checkout'))
        self.assertFalse(Application.objects.exists())
        self.assertFalse(Payment.objects.exists())

        other = Intake.objects.get(code='CLY-WD002-2027-JAN-ONLINE')
        response = self.client.post(reverse('admissions:apply'), {
            **payload,
            'selected_course': other.course_id,
            'selected_intake': other.pk,
            'save_draft': '1',
        })
        self.assertRedirects(response, reverse('admissions:apply'))
        draft.refresh_from_db()
        self.assertEqual(draft.selected_intake, other)

        admin = get_user_model().objects.create_superuser(
            username='review-admin', password='review-password'
        )
        self.client.force_login(admin)
        response = self.client.get(reverse('admin:admissions_registrationdraft_change', args=[draft.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tendai Moyo')

    def test_requires_development_and_explicit_database_authorization(self):
        with override_settings(DEBUG=False), self.assertRaises(CommandError):
            self.seed()
        with patch.dict(os.environ, {'CCMS_DEMO_ALLOWED_DATABASE': 'wrong'}):
            with self.assertRaises(CommandError):
                self.seed()
        with patch.dict(os.environ, {'CCMS_ALLOW_DEMO_DATA': '0'}):
            with self.assertRaises(CommandError):
                self.seed()
        with patch.dict(os.environ, {'CCMS_DEMO_PASSWORD': ''}):
            with self.assertRaises(CommandError):
                self.seed()
        self.assertFalse(Course.objects.exists())
        self.assertFalse(get_user_model().objects.filter(username=USERNAME).exists())

    def test_existing_demo_password_is_not_reset(self):
        self.seed()
        user = get_user_model().objects.get(username=USERNAME)
        user.set_password('Another-Valid-DemoPass-456!')
        user.save(update_fields=['password'])
        warnings = StringIO()
        call_command('seed_demo_data', stdout=StringIO(), stderr=warnings)
        user.refresh_from_db()
        self.assertTrue(user.check_password('Another-Valid-DemoPass-456!'))
        self.assertIn('existing demo password was preserved', warnings.getvalue())

    def test_existing_unrelated_account_and_course_are_not_changed(self):
        user = get_user_model().objects.create_user(
            username=USERNAME, email='other@example.test', password='other-password'
        )
        with self.assertRaises(CommandError):
            self.seed()
        user.refresh_from_db()
        self.assertEqual(user.email, 'other@example.test')
        self.assertFalse(Course.objects.exists())

        user.delete()
        course = Course.objects.create(
            name='Computer Literacy', short_description='Real course',
            description='Existing data', duration_days=10,
        )
        with self.assertRaises(CommandError):
            self.seed()
        course.refresh_from_db()
        self.assertEqual(course.description, 'Existing data')
        self.assertFalse(get_user_model().objects.filter(username=USERNAME).exists())
        self.assertFalse(Group.objects.filter(name=DEMO_GROUP).exists())

    def test_privileged_student_group_is_rejected(self):
        group = Group.objects.create(name='Student')
        group.permissions.add(Permission.objects.get(codename='change_course'))
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(get_user_model().objects.filter(username=USERNAME).exists())
        self.assertFalse(Course.objects.exists())
