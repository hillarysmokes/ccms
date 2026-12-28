from django.test import TestCase
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.core.models import AuditLog


class AuditLogTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='audit-admin',
            email='admin@example.test',
            password='strong-password-92',
        )
        self.actor = User.objects.create_user(username='audit-actor')
        self.record = AuditLog.objects.create(
            user=self.actor,
            action='payment_create',
            entity_type='Payment',
            entity_id='PAY-001',
            description='Manual payment recorded.',
        )

    def test_authorized_staff_can_filter_immutable_audit_records(self):
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse('audit:log'),
            {'action': 'payment_create', 'q': 'PAY-001'},
        )

        self.assertContains(response, 'Manual payment recorded.')
        self.assertContains(response, 'PAY-001')
        self.record.description = 'Changed'
        with self.assertRaises(ValidationError):
            self.record.save()

    def test_unprivileged_user_cannot_view_audit_log(self):
        user = User.objects.create_user(username='audit-outsider')
        self.client.force_login(user)

        self.assertEqual(self.client.get(reverse('audit:log')).status_code, 403)
