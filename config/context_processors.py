from django.conf import settings

from apps.core.models import Settings as CollegeSettings


def site_settings(request):
    college = CollegeSettings.objects_safe()
    return {
        'site_name': college.website_title or college.college_name or settings.COLLEGE_NAME,
        'site_email': college.college_email or settings.COLLEGE_EMAIL,
        'site_phone': college.college_phone or settings.COLLEGE_PHONE,
        'site_location': college.college_location or settings.COLLEGE_LOCATION,
        'site_logo': college.college_logo,
        'debug': settings.DEBUG,
    }
