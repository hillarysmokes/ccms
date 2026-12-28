from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import LoginAttempt


class AccountFlowTests(TestCase):
    def test_registration_creates_student_account_and_signs_in(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'new-student',
            'first_name': 'New',
            'last_name': 'Student',
            'email': 'student@example.test',
            'password1': 'strong-password-92',
            'password2': 'strong-password-92',
        })

        self.assertRedirects(response, reverse('student:dashboard'))
        user = User.objects.get(username='new-student')
        self.assertTrue(hasattr(user, 'student_profile'))
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password('strong-password-92'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_registration_rejects_duplicate_email(self):
        User.objects.create_user(
            username='existing',
            email='student@example.test',
            password='strong-password-92',
        )

        response = self.client.post(reverse('accounts:register'), {
            'username': 'another',
            'first_name': 'Another',
            'last_name': 'Student',
            'email': 'STUDENT@example.test',
            'password1': 'strong-password-92',
            'password2': 'strong-password-92',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'account with this email already exists')
        self.assertFalse(User.objects.filter(username='another').exists())

    def test_login_rejects_external_redirect(self):
        User.objects.create_user(
            username='student',
            password='strong-password-92',
        )

        response = self.client.post(
            reverse('accounts:login') + '?next=https://attacker.example',
            {'username': 'student', 'password': 'strong-password-92'},
        )

        self.assertRedirects(response, reverse('student:dashboard'))

    def test_repeated_failed_login_temporarily_locks_account_and_address(self):
        for _ in range(5):
            self.client.post(reverse('accounts:login'), {
                'username': 'student',
                'password': 'wrong-password',
            })

        response = self.client.post(reverse('accounts:login'), {
            'username': 'student',
            'password': 'another-wrong-password',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Too many unsuccessful attempts')
        self.assertEqual(LoginAttempt.objects.get().failures, 5)

    def test_logout_requires_post(self):
        user = User.objects.create_user(username='student', password='strong-password-92')
        self.client.force_login(user)

        response = self.client.get(reverse('accounts:logout'))

        self.assertEqual(response.status_code, 405)
