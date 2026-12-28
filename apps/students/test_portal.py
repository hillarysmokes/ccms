from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from apps.courses.models import Course


class PortalAccessTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(
            name='Course', short_description='Learn', description='Learn',
            duration_days=1, fee='80.00', published=True,
        )

    def test_public_pages_and_registration_to_course_selection(self):
        for url in (
            reverse('website:home'),
            reverse('website:about'),
            reverse('website:course-list'),
            reverse('website:course-detail', args=(self.course.slug,)),
            reverse('website:contact'),
        ):
            self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(reverse('accounts:register'), {
            'username': 'student', 'first_name': 'New', 'last_name': 'Student',
            'email': 'new@example.test', 'password1': 'strong-password-92',
            'password2': 'strong-password-92',
        })
        response = self.client.post(reverse('student:choose-course', args=(self.course.pk,)))
        self.assertEqual(response.status_code, 302)
        response = self.client.get(reverse('student:dashboard'))
        self.assertContains(response, 'Course')
        self.assertContains(response, '10.00')
        self.assertContains(response, '80.00')

    def test_obsolete_routes_are_unavailable(self):
        for url in (
            '/admissions/', '/admissions/apply/', '/staff/', '/academics/',
            '/communications/', '/reports/', '/documents/', '/audit/',
            '/finance/invoices/new/', '/intakes/',
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_only_superusers_access_admin_and_management(self):
        staff = User.objects.create_user(username='old-staff', is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('admin:index')).status_code, 302)
        self.assertEqual(self.client.get(reverse('student:admin-dashboard')).status_code, 302)
        admin = User.objects.create_superuser(username='admin', password='strong-password-92')
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse('student:admin-dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:courses_course_changelist')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:admissions_student_changelist')).status_code, 200)
        self.assertEqual(self.client.get('/admin/academics/').status_code, 404)
