from django.test import TestCase
from django.contrib.auth.models import Group, User
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from .models import Notification


class NotificationTests(TestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            username='communications-officer',
            password='strong-password-92',
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name='Communications Officer')
        self.sender.groups.add(group)
        self.recipient = User.objects.create_user(
            username='notification-student',
            email='student@example.test',
            password='strong-password-92',
        )

    def test_notification_compose_sends_mail_and_owner_can_mark_read(self):
        self.client.force_login(self.sender)
        with override_settings(
            EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
            DEFAULT_FROM_EMAIL='college@example.test',
        ):
            response = self.client.post(reverse('communications:compose'), {
                'recipient': self.recipient.pk,
                'title': 'Class update',
                'body': 'The next lesson starts at 09:00.',
                'link': '/',
            })

            notification = Notification.objects.get()
            self.assertEqual(len(mail.outbox), 1)
            self.assertEqual(mail.outbox[0].to, ['student@example.test'])
            self.assertRedirects(response, reverse('communications:sent-list'))
            notification.refresh_from_db()
            self.assertIsNotNone(notification.email_sent_at)

        self.client.force_login(self.recipient)
        response = self.client.post(
            reverse('communications:mark-read', args=(notification.pk,))
        )
        self.assertRedirects(response, '/')
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)

    def test_users_cannot_read_or_mark_another_users_notification(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            title='Private message',
            body='Only for this account.',
            sent_by=self.sender,
        )
        other_user = User.objects.create_user(username='other-notification-user')
        self.client.force_login(other_user)

        self.assertNotContains(
            self.client.get(reverse('communications:inbox')),
            notification.title,
        )
        self.assertEqual(
            self.client.post(
                reverse('communications:mark-read', args=(notification.pk,))
            ).status_code,
            404,
        )
        notification.refresh_from_db()
        self.assertIsNone(notification.read_at)

    def test_notification_rejects_external_redirect_links(self):
        self.client.force_login(self.sender)
        response = self.client.post(reverse('communications:compose'), {
            'recipient': self.recipient.pk,
            'title': 'Unsafe link',
            'body': 'This should not be accepted.',
            'link': '//evil.example/',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Notification.objects.exists())
