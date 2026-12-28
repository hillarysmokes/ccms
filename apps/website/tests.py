from datetime import date, time, timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.courses.models import Course, Intake

from .models import Announcement, CollegePage, CourseCategory, ContactSubmission, FAQ


class PublicWebsiteTests(TestCase):
    def setUp(self):
        cache.clear()
        self.category = CourseCategory.objects.create(name='Digital foundations')
        self.course = Course.objects.create(
            name='Computer Essentials',
            category=self.category,
            short_description='Practical computer skills.',
            description='An introductory course description.',
            duration_days=10,
            published=True,
        )

    def test_public_pages_render_and_course_search_filters(self):
        self.assertEqual(self.client.get(reverse('website:home')).status_code, 200)
        response = self.client.get(reverse('website:course-list'), {'q': 'computer'})
        self.assertContains(response, 'Computer Essentials')
        self.assertEqual(
            self.client.get(
                reverse('website:course-detail', args=('missing-course',))
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse('website:course-detail', args=(self.course.slug,))
            ).status_code,
            200,
        )

    def test_navigation_keeps_administration_to_superusers(self):
        student = User.objects.create_user(username='student')
        self.client.force_login(student)
        response = self.client.get(reverse('website:course-list'))
        self.assertNotContains(response, f'href="{reverse("admin:index")}"')
        self.assertNotContains(response, f'href="{reverse("communications:inbox")}"')

        admin = User.objects.create_superuser(username='admin', password='test-password')
        self.client.force_login(admin)
        response = self.client.get(reverse('website:course-list'))
        self.assertContains(response, f'href="{reverse("admin:index")}"')
        for route in (
            'finance:dashboard',
            'staff:dashboard',
            'academics:dashboard',
            'reports:dashboard',
            'communications:sent-list',
            'audit:log',
        ):
            self.assertNotContains(response, f'href="{reverse(route)}"')

    def test_unpublished_course_is_not_public(self):
        self.course.published = False
        self.course.save()

        response = self.client.get(
            reverse('website:course-detail', args=(self.course.slug,))
        )

        self.assertEqual(response.status_code, 404)
        self.assertNotContains(
            self.client.get(reverse('website:course-list')),
            'Computer Essentials',
        )

    def test_open_intake_requires_published_course_and_remaining_capacity(self):
        today = date.today()
        intake = Intake.objects.create(
            course=self.course,
            code='COMPUTER-TEST',
            start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=40),
            training_days='Monday-Friday',
            start_time=time(9),
            end_time=time(12),
            venue='College',
            max_capacity=10,
            application_closing_date=today + timedelta(days=10),
            training_mode='physical',
            status='open',
        )

        response = self.client.get(reverse('website:intake-list'))

        self.assertContains(response, intake.code)
        intake.application_closing_date = today - timedelta(days=1)
        intake.save()
        self.assertNotContains(
            self.client.get(reverse('website:intake-list')),
            intake.code,
        )

    def test_only_published_announcements_and_pages_are_rendered(self):
        hidden = Announcement.objects.create(
            title='Unpublished notice',
            excerpt='Private draft',
            body='Draft text',
        )
        public = Announcement.objects.create(
            title='College update',
            excerpt='An update for students.',
            body='Details for the public.',
            published=True,
        )
        CollegePage.objects.create(
            title='Privacy',
            slug='privacy',
            body='Published privacy information.',
            published=True,
        )
        FAQ.objects.create(question='How do I contact the college?', answer='Use the contact form.')

        listing = self.client.get(reverse('website:announcement-list'))
        self.assertContains(listing, public.title)
        self.assertNotContains(listing, hidden.title)
        self.assertContains(
            self.client.get(reverse('website:privacy')),
            'Published privacy information.',
        )
        self.assertContains(
            self.client.get(reverse('website:faq-list')),
            'How do I contact the college?',
        )

    def test_contact_form_stores_valid_messages_and_rejects_honeypot(self):
        payload = {
            'name': 'Test Person',
            'email': 'person@example.test',
            'phone': '',
            'subject': 'Course question',
            'message': '  Please send course details.  ',
            'website': '',
        }
        response = self.client.post(reverse('website:contact'), payload)

        self.assertRedirects(response, reverse('website:contact-success'))
        submission = ContactSubmission.objects.get()
        self.assertEqual(submission.message, 'Please send course details.')
        payload['email'] = 'bot@example.test'
        payload['website'] = 'https://spam.example'

        response = self.client.post(reverse('website:contact'), payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Unable to accept this submission.')
        self.assertEqual(ContactSubmission.objects.count(), 1)

    def test_contact_form_rate_limits_repeated_valid_messages(self):
        payload = {
            'name': 'Test Person',
            'email': 'person@example.test',
            'subject': 'Course question',
            'message': 'Please send course details.',
            'website': '',
        }
        for _ in range(5):
            self.assertEqual(
                self.client.post(reverse('website:contact'), payload).status_code,
                302,
            )

        response = self.client.post(reverse('website:contact'), payload)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Too many messages have been sent')
        self.assertEqual(ContactSubmission.objects.count(), 5)
