from django.test import TestCase
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.admissions.models import Enrollment, Student
from apps.courses.models import Course, Intake
from apps.website.models import CourseCategory

from .models import Assessment, Attendance, Certificate, Grade
from .services import issue_certificate, revoke_certificate


class AcademicWorkflowTests(TestCase):
    def setUp(self):
        self.academic_user = User.objects.create_user(
            username='academic-officer',
            password='strong-password-92',
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name='Academic Officer')
        self.academic_user.groups.add(group)
        self.student_user = User.objects.create_user(
            username='academic-student',
            first_name='Ari',
            last_name='Student',
            password='strong-password-92',
        )
        self.student = Student.objects.create(
            user=self.student_user,
            student_id='CCACAD0001',
            phone='0771234567',
        )
        category = CourseCategory.objects.create(name='Academic technology')
        course = Course.objects.create(
            name='Applied technology',
            category=category,
            short_description='Practical technology.',
            description='Course details.',
            duration_days=30,
            published=True,
        )
        today = date.today()
        self.intake = Intake.objects.create(
            course=course,
            code='ACA-TEST',
            start_date=today - timedelta(days=2),
            end_date=today + timedelta(days=28),
            training_days='Monday-Friday',
            start_time='09:00',
            end_time='12:00',
            venue='Main campus',
            max_capacity=2,
            application_open_date=today - timedelta(days=10),
            application_closing_date=today + timedelta(days=10),
            training_mode='physical',
            status='in_progress',
        )
        self.enrollment = Enrollment.objects.create(
            student=self.student,
            intake=self.intake,
            status='enrolled',
        )

    def test_assessment_grading_and_student_record_permissions(self):
        self.client.force_login(self.academic_user)
        response = self.client.post(
            reverse('academics:assessment-create', args=(self.intake.pk,)),
            {
                'title': 'Practical exam',
                'description': 'End-of-module practical.',
                'due_date': (date.today() + timedelta(days=1)).isoformat(),
                'maximum_score': '100.00',
                'weight': '100.00',
            },
        )
        assessment = Assessment.objects.get(title='Practical exam')
        self.assertRedirects(
            response,
            reverse('academics:intake-detail', args=(self.intake.pk,)),
        )

        response = self.client.post(
            reverse(
                'academics:grade-entry',
                args=(assessment.pk, self.enrollment.pk),
            ),
            {'score': '101.00', 'feedback': ''},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Grade.objects.exists())

        response = self.client.post(
            reverse(
                'academics:grade-entry',
                args=(assessment.pk, self.enrollment.pk),
            ),
            {'score': '88.00', 'feedback': 'Good work.'},
        )
        self.assertRedirects(
            response,
            reverse('academics:assessment-detail', args=(assessment.pk,)),
        )
        self.assertEqual(Grade.objects.get().percentage, Decimal('88.00'))

        self.client.force_login(self.student_user)
        response = self.client.get(reverse('academics:student-academics'))
        self.assertContains(response, 'Practical exam')
        self.assertContains(response, '88.00')
        self.assertEqual(
            self.client.get(
                reverse('academics:assessment-detail', args=(assessment.pk,))
            ).status_code,
            403,
        )

    def test_attendance_is_validated_and_unique_by_day(self):
        today = date.today()
        record = Attendance.objects.create(
            enrollment=self.enrollment,
            attendance_date=today,
            status='present',
            marked_by=self.academic_user,
        )
        self.assertEqual(record.status, 'present')
        with self.assertRaises(ValidationError):
            Attendance.objects.create(
                enrollment=self.enrollment,
                attendance_date=today,
                status='absent',
                marked_by=self.academic_user,
            )
        with self.assertRaises(ValidationError):
            Attendance.objects.create(
                enrollment=self.enrollment,
                attendance_date=today + timedelta(days=1),
                status='present',
                marked_by=self.academic_user,
            )

    def test_certificates_require_completion_and_are_owner_scoped(self):
        with self.assertRaises(ValidationError):
            issue_certificate(self.enrollment.pk, self.academic_user)

        self.enrollment.status = 'completed'
        self.enrollment.save()
        certificate = issue_certificate(self.enrollment.pk, self.academic_user)
        repeated = issue_certificate(self.enrollment.pk, self.academic_user)
        self.assertEqual(certificate.pk, repeated.pk)

        self.client.force_login(self.student_user)
        response = self.client.get(
            reverse('academics:certificate-download', args=(certificate.pk,))
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn(certificate.certificate_number, response['Content-Disposition'])

        other_user = User.objects.create_user(username='other-academic-student')
        self.client.force_login(other_user)
        self.assertEqual(
            self.client.get(
                reverse('academics:certificate-download', args=(certificate.pk,))
            ).status_code,
            403,
        )

        revoked = revoke_certificate(
            certificate.pk,
            self.academic_user,
            'Completion record was entered in error.',
        )
        self.assertIsNotNone(revoked.revoked_at)
        self.assertEqual(
            Certificate.objects.get(pk=certificate.pk).revocation_reason,
            'Completion record was entered in error.',
        )
