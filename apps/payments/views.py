import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.finance.models import Invoice

from .ecocash import (
    EcoCashError,
    checkout_configured as ecocash_checkout_configured,
    refresh_invoice_checkout as refresh_ecocash_checkout,
    start_invoice_checkout as start_ecocash_invoice_checkout,
)
from .forms import InvoiceCheckoutForm
from .models import FirstApplicationDeposit, InvoicePaymentAttempt, PaynowAttempt
from .paynow import (
    PaynowError,
    checkout_configured,
    deposit_verified,
    process_update,
    refresh_invoice_checkout as refresh_paynow_invoice_checkout,
    start_checkout,
    start_invoice_checkout as start_paynow_invoice_checkout,
)


logger = logging.getLogger(__name__)


@login_required
@require_GET
def deposit_checkout(request):
    deposit = FirstApplicationDeposit.objects.filter(user=request.user).first()
    if not deposit:
        messages.info(request, 'Save an application before continuing to deposit checkout.')
        return redirect('admissions:apply')
    return render(request, 'payments/deposit_checkout.html', {
        'deposit': deposit,
        'verified': deposit_verified(deposit),
        'checkout_configured': checkout_configured(),
        'requires_reconciliation': deposit.paynow_attempts.filter(
            state__in=(PaynowAttempt.State.STARTING, PaynowAttempt.State.UNKNOWN,
                       PaynowAttempt.State.REVIEW),
        ).exists(),
    })


@login_required
@require_POST
def deposit_start(request):
    try:
        attempt = start_checkout(request.user)
    except FirstApplicationDeposit.DoesNotExist:
        messages.error(request, 'Save an application before starting checkout.')
    except ValidationError as error:
        messages.error(request, '; '.join(error.messages))
    else:
        return redirect(attempt.checkout_url)
    return redirect('payments:deposit-checkout')


@csrf_exempt
@require_POST
def paynow_result(request):
    try:
        process_update(request.body)
    except PaynowError as error:
        logger.warning('Paynow notification was not processed: %s', error)
        return HttpResponse(status=503)
    return HttpResponse(status=200)


@login_required
@require_http_methods(['GET', 'POST'])
def invoice_checkout(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.select_related('student', 'student__user', 'application__course')
        .prefetch_related('lines'),
        pk=invoice_id,
        student__user=request.user,
    )
    active_attempt = invoice.online_payment_attempts.filter(
        status__in=(
            InvoicePaymentAttempt.Status.STARTING,
            InvoicePaymentAttempt.Status.PENDING,
            InvoicePaymentAttempt.Status.UNKNOWN,
            InvoicePaymentAttempt.Status.REVIEW,
        ),
    ).first()
    form = InvoiceCheckoutForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if active_attempt:
            return redirect('payments:invoice-payment-status', active_attempt.reference)
        provider = form.cleaned_data['provider']
        try:
            if provider == InvoicePaymentAttempt.Provider.PAYNOW:
                if not checkout_configured():
                    form.add_error(None, 'Paynow checkout is not configured.')
                else:
                    return_url = request.build_absolute_uri(
                        reverse('payments:invoice-checkout', args=(invoice.pk,))
                    )
                    attempt = start_paynow_invoice_checkout(
                        invoice.pk,
                        request.user,
                        return_url,
                    )
                    if attempt.checkout_url and attempt.status == InvoicePaymentAttempt.Status.PENDING:
                        return redirect(attempt.checkout_url)
                    return redirect('payments:invoice-payment-status', attempt.reference)
            elif provider == InvoicePaymentAttempt.Provider.ECOCASH:
                attempt = start_ecocash_invoice_checkout(
                    invoice.pk,
                    request.user,
                    form.cleaned_data['mobile_number'],
                )
                return redirect('payments:invoice-payment-status', attempt.reference)
        except (ValidationError, PaynowError, EcoCashError) as error:
            form.add_error(None, str(error))
    return render(request, 'payments/invoice_checkout.html', {
        'invoice': invoice,
        'form': form,
        'active_attempt': active_attempt,
        'paynow_configured': checkout_configured(),
        'ecocash_configured': ecocash_checkout_configured(),
    })


@login_required
@require_GET
def invoice_payment_status(request, reference):
    attempt = get_object_or_404(
        InvoicePaymentAttempt.objects.select_related(
            'invoice',
            'invoice__student',
            'invoice__application__course',
        ),
        reference=reference,
        student__user=request.user,
    )
    return _render_invoice_payment_status(request, attempt)


@login_required
@require_POST
def invoice_payment_refresh(request, reference):
    attempt = get_object_or_404(
        InvoicePaymentAttempt.objects.select_related('invoice'),
        reference=reference,
        student__user=request.user,
    )
    try:
        if attempt.provider == InvoicePaymentAttempt.Provider.ECOCASH:
            refresh_ecocash_checkout(attempt.pk)
        else:
            refresh_paynow_invoice_checkout(attempt)
    except (ValidationError, EcoCashError, PaynowError) as error:
        logger.warning(
            'Payment status refresh failed for online invoice attempt %s: %s',
            attempt.pk,
            error,
        )
        messages.error(request, 'Payment status could not be verified yet. Please try again.')
    return redirect('payments:invoice-payment-status', attempt.reference)


def _render_invoice_payment_status(request, attempt, error=None):
    if request.method == 'POST':
        return render(request, 'payments/invoice_payment_status.html', {
            'invoice': attempt.invoice,
            'attempt': attempt,
            'refresh_error': error,
        })
    return render(request, 'payments/invoice_payment_status.html', {
        'invoice': attempt.invoice,
        'attempt': attempt,
        'refresh_error': error,
    })


@csrf_exempt
@require_POST
def ecocash_notify(request, reference):
    attempt = InvoicePaymentAttempt.objects.filter(
        reference=reference,
        provider=InvoicePaymentAttempt.Provider.ECOCASH,
    ).first()
    if not attempt:
        raise Http404
    try:
        refresh_ecocash_checkout(attempt.pk, callback=True)
    except (ValidationError, EcoCashError) as error:
        logger.warning(
            'EcoCash callback could not be verified for attempt %s: %s',
            attempt.pk,
            error,
        )
        return HttpResponse(status=503)
    return HttpResponse(status=200)
