"""
URL configuration for CCMS 2.0 (Clyix Computer College Management System).

Main URL router for all application paths.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

kept_admin_models = {
    ('auth', 'user'),
    ('admissions', 'student'),
    ('core', 'settings'),
    ('courses', 'course'),
    ('finance', 'invoice'),
    ('finance', 'payment'),
    ('finance', 'paymentallocation'),
    ('finance', 'paymentreversal'),
    ('payments', 'firstapplicationdeposit'),
    ('payments', 'paynowattempt'),
    ('payments', 'invoicepaymentattempt'),
    ('students', 'courseenrollment'),
    ('students', 'creditentry'),
    ('students', 'depositinvoice'),
    ('students', 'courseinvoice'),
    ('website', 'coursecategory'),
    ('website', 'collegepage'),
    ('website', 'contactsubmission'),
}
for model in tuple(admin.site._registry):
    if (model._meta.app_label, model._meta.model_name) not in kept_admin_models:
        admin.site.unregister(model)

urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),

    # Public Website
    path('', include('apps.website.urls', namespace='website')),

    # Accounts (Login, Registration, etc.)
    path('accounts/', include('apps.accounts.urls', namespace='accounts')),

    # Student Portal
    path('student/', include('apps.students.urls', namespace='student')),

    # Finance
    path('finance/', include('apps.finance.urls', namespace='finance')),

    # Payments
    path('payments/', include('apps.payments.urls', namespace='payments')),

]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
