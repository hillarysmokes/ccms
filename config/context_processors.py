"""
Context processors for CCMS.

Provides common template variables across all views.
"""

from django.conf import settings

from apps.core.models import Settings as CollegeSettings


def site_settings(request):
    """Add site settings to template context."""
    college = CollegeSettings.objects_safe()
    user = request.user
    can_manage_finance = user.is_staff and (
        user.is_superuser
        or user.has_perm('finance.view_invoice')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Finance Officer',
            )
        ).exists()
    )
    can_manage_staff = user.is_staff and (
        user.is_superuser
        or user.has_perm('staff.view_staffprofile')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'HR Officer',
            )
        ).exists()
    )
    can_manage_academics = user.is_staff and (
        user.is_superuser
        or user.has_module_perms('academics')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Academic Officer',
            )
        ).exists()
    )
    can_view_reports = user.is_staff and (
        user.is_superuser
        or user.has_perm('reports.view_reports')
        or user.groups.filter(
            name__in=('Super Administrator', 'College Administrator')
        ).exists()
    )
    can_manage_communications = user.is_staff and (
        user.is_superuser
        or user.has_module_perms('communications')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Communications Officer',
            )
        ).exists()
    )
    can_view_audit = user.is_staff and (
        user.is_superuser
        or user.has_perm('core.view_auditlog')
        or user.groups.filter(
            name__in=('Super Administrator', 'College Administrator')
        ).exists()
    )
    can_view_admissions_report = user.is_staff and (
        user.is_superuser
        or user.has_perm('admissions.view_application')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Admissions Officer',
            )
        ).exists()
    )
    can_view_finance_report = user.is_staff and (
        user.is_superuser
        or user.has_perm('finance.view_invoice')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Finance Officer',
            )
        ).exists()
    )
    return {
        'site_name': college.website_title or college.college_name or settings.COLLEGE_NAME,
        'site_email': college.college_email or settings.COLLEGE_EMAIL,
        'site_phone': college.college_phone or settings.COLLEGE_PHONE,
        'site_location': college.college_location or settings.COLLEGE_LOCATION,
        'site_logo': college.college_logo,
        'can_manage_finance': can_manage_finance,
        'can_manage_staff': can_manage_staff,
        'can_manage_academics': can_manage_academics,
        'can_view_reports': can_view_reports,
        'can_manage_communications': can_manage_communications,
        'can_view_audit': can_view_audit,
        'can_view_admissions_report': can_view_admissions_report,
        'can_view_finance_report': can_view_finance_report,
        'debug': settings.DEBUG,
    }
