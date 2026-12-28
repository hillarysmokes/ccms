import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.admissions.models import Student
from apps.courses.models import Course
from apps.finance.models import Payment
from apps.payments.ecocash import EcoCashError, refresh_invoice_checkout as refresh_ecocash
from apps.payments.models import InvoicePaymentAttempt
from apps.payments.paynow import PaynowError, refresh_invoice_checkout as refresh_paynow


logger = logging.getLogger(__name__)
superuser_required = user_passes_test(lambda user: user.is_active and user.is_superuser)


@login_required
@superuser_required
@require_GET
def dashboard(request):
    attempts = InvoicePaymentAttempt.objects.select_related(
        'student__user', 'invoice',
    ).order_by('-created_at')
    return render(request, 'students/admin_dashboard.html', {
        'student_count': Student.objects.count(),
        'course_count': Course.objects.filter(published=True).count(),
        'collections': Payment.objects.filter(status='confirmed', currency='USD').aggregate(
            total=Sum('amount'),
        )['total'],
        'pending_count': attempts.filter(
            Q(status__in=('starting', 'pending', 'unknown', 'review')) | Q(late_success=True),
        ).count(),
        'failed_count': attempts.filter(status='failed').count(),
        'attempts': attempts[:30],
    })


@login_required
@superuser_required
@require_POST
def reconcile(request, reference):
    attempt = get_object_or_404(InvoicePaymentAttempt, reference=reference)
    try:
        if attempt.provider == InvoicePaymentAttempt.Provider.ECOCASH:
            attempt = refresh_ecocash(attempt.pk)
        else:
            attempt = refresh_paynow(attempt)
    except (ValidationError, EcoCashError, PaynowError) as error:
        logger.warning('Payment reconciliation failed for attempt %s: %s', attempt.pk, error)
        messages.error(request, 'Payment could not be verified. Check provider records.')
    else:
        messages.info(request, f'Payment status: {attempt.get_status_display()}.')
    return redirect('student:admin-dashboard')
