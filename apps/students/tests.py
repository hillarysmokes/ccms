from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.admissions.models import Student


class StudentPortalTests(TestCase):
    def setUp(self):
        self.student_user = User.objects.create_user(
            username='student',
            first_name='Sam',
            last_name='Learner',
            password='strong-password-92',
        )
        self.student = Student.objects.create(
            user=self.student_user,
            student_id='CC20260001',
            phone='0771234567',
        )

    def test_portal_shows_only_authenticated_student_profile(self):
        response = self.client.get(reverse('student:dashboard'))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('student:dashboard')}",
        )

        self.client.force_login(self.student_user)
        response = self.client.get(reverse('student:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.student.student_id)

    def test_student_can_update_contact_fields_but_not_student_number(self):
        self.client.force_login(self.student_user)

        response = self.client.post(reverse('student:profile'), {
            'phone': '0777654321',
            'whatsapp': '',
            'residential_area': 'Newtown',
            'address': 'Updated address',
            'emergency_contact_name': 'Contact Person',
            'emergency_contact_phone': '0770000000',
            'student_id': 'CHANGED',
        })

        self.assertRedirects(response, reverse('student:profile'))
        self.student.refresh_from_db()
        self.assertEqual(self.student.phone, '0777654321')
        self.assertEqual(self.student.student_id, 'CC20260001')

    def test_suspended_student_cannot_open_portal(self):
        self.student.status = 'suspended'
        self.student.save()
        self.client.force_login(self.student_user)

        response = self.client.get(reverse('student:dashboard'))

        self.assertRedirects(response, reverse('admissions:application-list'))
