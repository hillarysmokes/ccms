"""
URL configuration for CCMS 2.0 (Clyix Computer College Management System).

Main URL router for all application paths.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),

    # Public Website
    path('', include('apps.website.urls', namespace='website')),

    # Accounts (Login, Registration, etc.)
    path('accounts/', include('apps.accounts.urls', namespace='accounts')),

    # Student Portal
    path('student/', include('apps.students.urls', namespace='student')),

    # Admissions
    path('admissions/', include('apps.admissions.urls', namespace='admissions')),

    # Finance
    path('finance/', include('apps.finance.urls', namespace='finance')),

    # Payments
    path('payments/', include('apps.payments.urls', namespace='payments')),

    # Courses
    path('courses/', include('apps.courses.urls', namespace='courses')),

    # Staff
    path('staff/', include('apps.staff.urls', namespace='staff')),

    # Academics
    path('academics/', include('apps.academics.urls', namespace='academics')),

    # Communications
    path('communications/', include('apps.communications.urls', namespace='communications')),

    # Reports
    path('reports/', include('apps.reports.urls', namespace='reports')),

    # Documents
    path('documents/', include('apps.documents.urls', namespace='documents')),

    # Audit
    path('audit/', include('apps.audit.urls', namespace='audit')),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
