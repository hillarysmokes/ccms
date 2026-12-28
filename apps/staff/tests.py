from django.test import TestCase
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.urls import reverse

from .models import StaffProfile


class StaffProfileTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='college-admin',
            password='strong-password-92',
            is_staff=True,
        )
        group, _ = Group.objects.get_or_create(name='College Administrator')
        self.admin.groups.add(group)
        self.staff_user = User.objects.create_user(
            username='lecturer',
            first_name='Lee',
            last_name='Lecturer',
            email='lee@example.test',
            password='strong-password-92',
            is_staff=True,
        )

    def test_admin_can_create_staff_profile(self):
        self.client.force_login(self.admin)

        response = self.client.post(reverse('staff:profile-create'), {
            'user': self.staff_user.pk,
            'job_title': 'Lecturer',
            'department': 'Computing',
            'phone': '0771234567',
            'hire_date': '2025-01-01',
            'status': 'active',
        })

        profile = StaffProfile.objects.get(user=self.staff_user)
        self.assertRedirects(
            response,
            reverse('staff:profile-detail', args=(profile.pk,)),
        )
        self.assertTrue(profile.staff_id.startswith('STAFF'))

    def test_staff_profile_is_private_to_owner_and_authorized_staff(self):
        profile = StaffProfile.objects.create(
            user=self.staff_user,
            job_title='Lecturer',
            department='Computing',
        )
        self.client.force_login(self.staff_user)
        self.assertEqual(
            self.client.get(
                reverse('staff:profile-detail', args=(profile.pk,))
            ).status_code,
            200,
        )
        self.client.force_login(User.objects.create_user(username='unrelated'))
        self.assertEqual(
            self.client.get(
                reverse('staff:profile-detail', args=(profile.pk,))
            ).status_code,
            403,
        )

    def test_role_setup_command_is_safe_to_run_repeatedly(self):
        call_command('setup_roles', stdout=None)
        call_command('setup_roles', stdout=None)

        finance_group = Group.objects.get(name='Finance Officer')
        self.assertTrue(
            finance_group.permissions.filter(
                content_type__app_label='finance',
                codename='view_invoice',
            ).exists()
        )
        self.assertFalse(finance_group.permissions.filter(
            content_type__app_label='staff',
            codename='change_staffprofile',
        ).exists())
