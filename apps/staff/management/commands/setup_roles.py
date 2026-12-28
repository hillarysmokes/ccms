from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


ROLE_APPS = {
    'Super Administrator': None,
    'College Administrator': None,
    'Finance Officer': ('finance',),
    'Admissions Officer': ('admissions', 'reports'),
    'Academic Officer': ('academics',),
    'HR Officer': ('staff',),
    'Communications Officer': ('communications',),
}

CCMS_APPS = {
    'accounts',
    'academics',
    'admissions',
    'audit',
    'communications',
    'core',
    'courses',
    'documents',
    'finance',
    'auth',
    'payments',
    'reports',
    'staff',
    'students',
    'website',
}


class Command(BaseCommand):
    help = 'Create standard CCMS staff groups and add their application permissions.'

    def handle(self, *args, **options):
        for name, app_labels in ROLE_APPS.items():
            group, created = Group.objects.get_or_create(name=name)
            allowed_apps = CCMS_APPS if app_labels is None else set(app_labels)
            permissions = Permission.objects.filter(
                content_type__app_label__in=allowed_apps,
            )
            group.permissions.add(*permissions)
            action = 'Created' if created else 'Updated'
            self.stdout.write(f'{action} {name} role.')
