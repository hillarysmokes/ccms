"""
Context processors for CCMS.

Provides common template variables across all views.
"""

from django.conf import settings


def site_settings(request):
    """Add site settings to template context."""
    return {
        'site_name': settings.COLLEGE_NAME,
        'site_email': settings.COLLEGE_EMAIL,
        'site_phone': settings.COLLEGE_PHONE,
        'site_location': settings.COLLEGE_LOCATION,
        'debug': settings.DEBUG,
    }
