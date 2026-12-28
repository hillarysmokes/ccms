from datetime import date, time, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.website.models import CourseCategory

from .models import Course, Intake


class CourseModelTests(TestCase):
    def setUp(self):
        self.category = CourseCategory.objects.create(name='Digital skills')

    def test_course_slugs_are_generated_and_disambiguated(self):
        first = Course.objects.create(
            name='Digital Skills',
            category=self.category,
            short_description='Introductory course',
            description='Course details',
            duration_days=5,
        )
        second = Course.objects.create(
            name='Digital Skills',
            category=self.category,
            short_description='Another course',
            description='Course details',
            duration_days=5,
        )

        self.assertEqual(first.slug, 'digital-skills')
        self.assertEqual(second.slug, 'digital-skills-2')

    def test_intake_rejects_closing_before_opening(self):
        today = date.today()
        course = Course.objects.create(
            name='Office skills',
            category=self.category,
            short_description='Learn office tools',
            description='Course details',
            duration_days=5,
        )
        intake = Intake(
            course=course,
            code='OFFICE-TEST',
            start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=35),
            training_days='Monday-Friday',
            start_time=time(9),
            end_time=time(12),
            venue='College',
            max_capacity=10,
            application_open_date=today + timedelta(days=5),
            application_closing_date=today,
            training_mode='physical',
        )

        with self.assertRaises(ValidationError):
            intake.full_clean()

    def test_application_open_flag_checks_schedule_and_capacity(self):
        today = date.today()
        course = Course.objects.create(
            name='Web skills',
            category=self.category,
            short_description='Build for the web',
            description='Course details',
            duration_days=5,
            published=True,
        )
        intake = Intake.objects.create(
            course=course,
            code='WEB-TEST',
            start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=35),
            training_days='Monday-Friday',
            start_time=time(9),
            end_time=time(12),
            venue='College',
            max_capacity=1,
            application_open_date=today - timedelta(days=1),
            application_closing_date=today + timedelta(days=10),
            training_mode='physical',
            status='open',
        )

        self.assertTrue(intake.is_application_open)


class CourseAdminTests(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_superuser(
            username='course-admin', password='test-password'
        )
        self.client.force_login(admin)

    def test_create_and_edit_course_with_generated_slug(self):
        add_url = reverse('admin:courses_course_add')
        self.assertEqual(self.client.get(add_url).status_code, 200)

        response = self.client.post(add_url, {
            'name': 'Computer Essentials',
            'short_description': 'Computer basics',
            'description': 'A practical introduction.',
            'fee': '50.00',
            'duration_days': '5',
            'training_mode': 'physical',
            '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        course = Course.objects.get(name='Computer Essentials')
        self.assertEqual(course.slug, 'computer-essentials')

        change_url = reverse('admin:courses_course_change', args=[course.pk])
        self.assertEqual(self.client.get(change_url).status_code, 200)
        response = self.client.post(change_url, {
            'name': 'Computer Essentials Updated',
            'short_description': course.short_description,
            'description': course.description,
            'fee': '50.00',
            'duration_days': '5',
            'training_mode': 'physical',
            '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        course.refresh_from_db()
        self.assertEqual(course.name, 'Computer Essentials Updated')
        self.assertEqual(course.slug, 'computer-essentials')
