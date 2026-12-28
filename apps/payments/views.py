import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import FirstApplicationDeposit, PaynowAttempt
from .paynow import PaynowError, checkout_configured, deposit_verified, process_update, start_checkout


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
