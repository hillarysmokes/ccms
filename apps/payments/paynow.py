import hashlib
import hmac
import logging
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlsplit
from uuid import uuid4

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.admissions.models import Student
from apps.finance.models import Invoice, Payment, PaymentReversal

from .models import FirstApplicationDeposit, InvoicePaymentAttempt, PaynowAttempt
from .settlement import confirm_invoice_payment


logger = logging.getLogger(__name__)
INITIATE_URL = 'https://www.paynow.co.zw/interface/initiatetransaction'
ACTIVE_STATES = (
    PaynowAttempt.State.STARTING,
    PaynowAttempt.State.PENDING,
    PaynowAttempt.State.UNKNOWN,
    PaynowAttempt.State.REVIEW,
)
PAID_STATUSES = {'paid', 'awaiting delivery', 'delivered'}
REVIEW_STATUSES = {'refunded', 'disputed'}


class PaynowError(Exception):
    pass


def _https_url(value, hosts=None):
    try:
        parts = urlsplit(value)
        return bool(
            parts.scheme == 'https' and parts.hostname
            and parts.username is None and parts.password is None
            and parts.port in (None, 443) and not parts.fragment
            and (hosts is None or parts.hostname in hosts)
        )
    except ValueError:
        return False


def checkout_configured():
    return bool(
        settings.PAYNOW_DEPOSIT_ENABLED
        and settings.PAYNOW_MODE in {'test', 'live'}
        and (settings.PAYNOW_MODE != 'live' or settings.PAYNOW_LIVE_APPROVED)
        and settings.PAYNOW_CURRENCY == 'USD'
        and settings.PAYNOW_INTEGRATION_ID
        and settings.PAYNOW_INTEGRATION_KEY
        and _https_url(settings.PAYNOW_RETURN_URL)
        and _https_url(settings.PAYNOW_RESULT_URL)
    )


def _provider_url(value):
    hosts = {'www.paynow.co.zw'}
    if settings.PAYNOW_MODE == 'test':
        hosts.add('staging.paynow.co.zw')
    if not _https_url(value, hosts):
        raise PaynowError('Invalid Paynow URL.')
    return value


def _signature(fields):
    values = ''.join(value for name, value in fields if name.lower() != 'hash')
    return hashlib.sha512(
        (values + settings.PAYNOW_INTEGRATION_KEY).encode('utf-8')
    ).hexdigest().upper()


def _parse_signed(content):
    if len(content) > 16384:
        raise PaynowError('Paynow message is too large.')
    try:
        fields = parse_qsl(
            content.decode('utf-8'), keep_blank_values=True, strict_parsing=True,
        )
    except (UnicodeDecodeError, ValueError) as error:
        raise PaynowError('Invalid Paynow message.') from error
    names = [name.lower() for name, _ in fields]
    if len(names) != len(set(names)) or names.count('hash') != 1:
        raise PaynowError('Invalid Paynow message fields.')
    values = {name.lower(): value for name, value in fields}
    supplied_hash = values['hash'].upper()
    if not supplied_hash.isascii() or not hmac.compare_digest(supplied_hash, _signature(fields)):
        raise PaynowError('Paynow message authentication failed.')
    return values


def _post(url, data):
    try:
        with requests.post(
            url, data=data, timeout=(5, 15), allow_redirects=False, stream=True,
        ) as response:
            if response.status_code != 200:
                raise PaynowError('Paynow returned an unexpected HTTP status.')
            content = bytearray()
            for chunk in response.iter_content(chunk_size=4096):
                content.extend(chunk)
                if len(content) > 16384:
                    raise PaynowError('Paynow message is too large.')
    except requests.RequestException as error:
        raise PaynowError('Could not contact Paynow.') from error
    return _parse_signed(bytes(content))


def deposit_verified(deposit):
    if not deposit or not deposit.payment_id or deposit.needs_review:
        return False
    payment = deposit.payment
    return bool(
        payment.status == 'confirmed'
        and payment.method == 'paynow'
        and payment.amount == deposit.amount
        and payment.currency == deposit.currency
        and not PaymentReversal.objects.filter(payment=payment).exists()
    )


def start_checkout(user):
    if not checkout_configured():
        raise ValidationError('Paynow checkout is not configured.')
    with transaction.atomic():
        deposit = FirstApplicationDeposit.objects.select_for_update().get(user=user)
        if deposit.payment_id or deposit.needs_review:
            raise ValidationError('This deposit cannot be paid again.')
        draft = getattr(user, 'registration_draft', None)
        if not draft or not draft.selected_course or not draft.selected_intake:
            raise ValidationError('Save an application with a course and intake first.')
        if draft.selected_course.fee < deposit.amount:
            raise ValidationError('Contact admissions: the course fee is less than the deposit.')
        if not draft.selected_intake.is_application_open or not draft.selected_course.published:
            raise ValidationError('The selected intake is no longer accepting applications.')
        attempt = deposit.paynow_attempts.filter(state__in=ACTIVE_STATES).first()
        if attempt:
            if attempt.state == PaynowAttempt.State.PENDING and attempt.checkout_url:
                return attempt
            raise ValidationError('An earlier payment attempt requires reconciliation.')
        attempt = PaynowAttempt.objects.create(deposit=deposit)

    fields = [
        ('id', str(settings.PAYNOW_INTEGRATION_ID)),
        ('reference', str(attempt.reference)),
        ('amount', str(deposit.amount)),
        ('additionalinfo', 'First application deposit'),
        ('returnurl', settings.PAYNOW_RETURN_URL),
        ('resulturl', settings.PAYNOW_RESULT_URL),
        ('status', 'Message'),
    ]
    fields.append(('hash', _signature(fields)))
    try:
        result = _post(INITIATE_URL, fields)
        if result.get('status', '').lower() != 'ok':
            raise PaynowError('Paynow did not confirm checkout initiation.')
        checkout_url = _provider_url(result['browserurl'])
        poll_url = _provider_url(result['pollurl'])
    except (PaynowError, KeyError) as error:
        PaynowAttempt.objects.filter(
            pk=attempt.pk, state=PaynowAttempt.State.STARTING,
        ).update(state=PaynowAttempt.State.UNKNOWN)
        logger.warning('Paynow initiation requires reconciliation for attempt %s.', attempt.pk)
        raise ValidationError(
            'Checkout could not be confirmed. Contact admissions before retrying.'
        ) from error

    with transaction.atomic():
        FirstApplicationDeposit.objects.select_for_update().get(pk=deposit.pk)
        attempt = PaynowAttempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt.poll_url and attempt.poll_url != poll_url:
            raise ValidationError('The payment attempt requires reconciliation.')
        attempt.poll_url = poll_url
        attempt.checkout_url = checkout_url
        if attempt.state == PaynowAttempt.State.STARTING:
            attempt.state = PaynowAttempt.State.PENDING
        attempt.save(update_fields=('poll_url', 'checkout_url', 'state', 'updated_at'))
        if attempt.state != PaynowAttempt.State.PENDING:
            raise ValidationError('This payment attempt is no longer awaiting checkout.')
    return attempt


def _check_status(values, attempt):
    try:
        amount = Decimal(values['amount'])
        if not amount.is_finite() or amount != attempt.deposit.amount:
            raise PaynowError('Paynow amount does not match.')
        if values['reference'] != str(attempt.reference):
            raise PaynowError('Paynow reference does not match.')
        if not values['paynowreference'] or len(values['paynowreference']) > 100:
            raise PaynowError('Invalid Paynow transaction reference.')
        _provider_url(values['pollurl'])
        return values['status'].strip().lower()
    except (KeyError, InvalidOperation) as error:
        raise PaynowError('Incomplete Paynow status.') from error


def process_update(content):
    if not checkout_configured():
        raise PaynowError('Paynow is not configured.')
    notification = _parse_signed(content)
    try:
        attempt = PaynowAttempt.objects.select_related('deposit').get(
            reference=notification['reference']
        )
    except (PaynowAttempt.DoesNotExist, ValidationError):
        return process_invoice_update(notification)
    except (KeyError, ValueError, ValidationError) as error:
        raise PaynowError('Unknown Paynow transaction.') from error
    status = _check_status(notification, attempt)
    if status not in PAID_STATUSES | REVIEW_STATUSES | {'cancelled'}:
        return
    poll_url = _provider_url(notification['pollurl'])
    if attempt.poll_url and attempt.poll_url != poll_url:
        raise PaynowError('Paynow polling URL does not match.')
    confirmed = _post(poll_url, {})
    confirmed_status = _check_status(confirmed, attempt)
    if (
        confirmed['paynowreference'] != notification['paynowreference']
        or confirmed['pollurl'] != poll_url
    ):
        raise PaynowError('Paynow status confirmation did not match.')
    if confirmed_status not in PAID_STATUSES | REVIEW_STATUSES | {'cancelled'}:
        raise PaynowError('Paynow status confirmation is not final.')

    with transaction.atomic():
        deposit = FirstApplicationDeposit.objects.select_for_update().get(pk=attempt.deposit_id)
        attempt = PaynowAttempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt.poll_url and attempt.poll_url != poll_url:
            raise PaynowError('Paynow polling URL changed.')
        if attempt.paynow_reference and attempt.paynow_reference != confirmed['paynowreference']:
            raise PaynowError('Paynow transaction reference changed.')
        attempt.poll_url = poll_url
        attempt.paynow_reference = confirmed['paynowreference']
        if confirmed_status in PAID_STATUSES:
            if not attempt.payment_id:
                try:
                    with transaction.atomic():
                        attempt.payment = Payment.objects.create(
                            method='paynow',
                            status='confirmed',
                            amount=deposit.amount,
                            currency=deposit.currency,
                            external_reference=f'paynow:{attempt.paynow_reference}',
                            confirmed_at=timezone.now(),
                        )
                except IntegrityError as error:
                    raise PaynowError('Paynow transaction reference is already used.') from error
            other_active = deposit.paynow_attempts.exclude(pk=attempt.pk).filter(
                state__in=ACTIVE_STATES,
            ).exists()
            if (deposit.payment_id and deposit.payment_id != attempt.payment_id) or other_active:
                deposit.needs_review = True
            elif not deposit.payment_id:
                deposit.payment = attempt.payment
            attempt.state = PaynowAttempt.State.PAID
        elif confirmed_status in REVIEW_STATUSES or (
            confirmed_status == 'cancelled' and attempt.payment_id
        ):
            deposit.needs_review = True
            if not deposit.paynow_attempts.exclude(pk=attempt.pk).filter(
                state__in=ACTIVE_STATES,
            ).exists():
                attempt.state = PaynowAttempt.State.REVIEW
        elif confirmed_status == 'cancelled':
            attempt.state = PaynowAttempt.State.CANCELLED
        deposit.save(update_fields=('payment', 'needs_review', 'updated_at'))
        attempt.save(update_fields=(
            'poll_url', 'paynow_reference', 'payment', 'state', 'updated_at',
        ))
        if deposit.needs_review:
            logger.error('Paynow deposit %s requires financial reconciliation.', deposit.pk)


def start_invoice_checkout(invoice_id, user, return_url):
    if not checkout_configured():
        raise ValidationError('Paynow checkout is not configured.')
    with transaction.atomic():
        Student.objects.select_for_update().get(user=user, invoices__pk=invoice_id)
        invoice = Invoice.objects.select_for_update().select_related('student').get(
            pk=invoice_id,
            student__user=user,
        )
        if invoice.status in {'draft', 'cancelled'} or invoice.balance_due <= 0:
            raise ValidationError('This invoice is not available for online payment.')
        if invoice.currency != settings.PAYNOW_CURRENCY:
            raise ValidationError('This invoice currency does not match Paynow configuration.')
        active = invoice.online_payment_attempts.filter(status__in=ACTIVE_STATES).first()
        if active:
            if active.provider == InvoicePaymentAttempt.Provider.PAYNOW:
                return active
            raise ValidationError('Another payment attempt for this invoice is unresolved.')
        try:
            with transaction.atomic():
                attempt = InvoicePaymentAttempt.objects.create(
                    invoice=invoice,
                    student=invoice.student,
                    provider=InvoicePaymentAttempt.Provider.PAYNOW,
                    amount=invoice.balance_due,
                    currency=invoice.currency,
                    client_correlator=f'paynow-{uuid4().hex}',
                    reference_code=f'CCMS-{uuid4().hex.upper()}',
                    status=InvoicePaymentAttempt.Status.STARTING,
                )
        except IntegrityError:
            active = invoice.online_payment_attempts.filter(status__in=ACTIVE_STATES).first()
            if active:
                return active
            raise ValidationError('A payment attempt could not be created.')

    fields = [
        ('id', str(settings.PAYNOW_INTEGRATION_ID)),
        ('reference', attempt.reference_code),
        ('amount', str(attempt.amount)),
        ('additionalinfo', f'Invoice {invoice.invoice_number}'),
        ('returnurl', return_url),
        ('resulturl', settings.PAYNOW_RESULT_URL),
        ('status', 'Message'),
    ]
    fields.append(('hash', _signature(fields)))
    try:
        result = _post(INITIATE_URL, fields)
        if result.get('status', '').lower() != 'ok':
            raise PaynowError('Paynow did not confirm checkout initiation.')
        checkout_url = _provider_url(result['browserurl'])
        poll_url = _provider_url(result['pollurl'])
    except (PaynowError, KeyError) as error:
        InvoicePaymentAttempt.objects.filter(
            pk=attempt.pk,
            status=InvoicePaymentAttempt.Status.STARTING,
        ).update(status=InvoicePaymentAttempt.Status.UNKNOWN)
        logger.warning('Paynow invoice attempt %s requires reconciliation.', attempt.pk)
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)

    with transaction.atomic():
        attempt = InvoicePaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
        attempt.checkout_url = checkout_url
        attempt.poll_url = poll_url
        if attempt.status == InvoicePaymentAttempt.Status.STARTING:
            attempt.status = InvoicePaymentAttempt.Status.PENDING
        attempt.api_response = {
            'status': result.get('status'),
            'reference': result.get('reference'),
        }
        attempt.save(update_fields=(
            'checkout_url', 'poll_url', 'status', 'api_response', 'updated_at',
        ))
    return attempt


def _check_invoice_status(values, attempt):
    try:
        amount = Decimal(values['amount'])
        if (
            not amount.is_finite()
            or amount != attempt.amount
            or values['reference'] != attempt.reference_code
        ):
            raise PaynowError('Paynow invoice amount or reference does not match.')
        if not values['paynowreference'] or len(values['paynowreference']) > 100:
            raise PaynowError('Invalid Paynow invoice transaction reference.')
        poll_url = _provider_url(values['pollurl'])
        return values['status'].strip().lower(), values['paynowreference'], poll_url
    except (KeyError, InvalidOperation) as error:
        raise PaynowError('Incomplete Paynow invoice status.') from error


def refresh_invoice_checkout(attempt):
    if attempt.provider != InvoicePaymentAttempt.Provider.PAYNOW:
        raise PaynowError('Unknown Paynow invoice transaction.')
    if attempt.status in {
        InvoicePaymentAttempt.Status.PAID,
        InvoicePaymentAttempt.Status.FAILED,
    }:
        return attempt
    if not attempt.poll_url:
        raise PaynowError('Paynow invoice transaction requires reconciliation.')
    confirmed = _post(attempt.poll_url, {})
    status, provider_reference, poll_url = _check_invoice_status(confirmed, attempt)
    if (
        poll_url != attempt.poll_url
        or (
            attempt.provider_reference
            and attempt.provider_reference != provider_reference
        )
    ):
        raise PaynowError('Paynow invoice polling URL changed.')
    if status in PAID_STATUSES:
        confirm_invoice_payment(attempt.pk, provider_reference)
    elif status in REVIEW_STATUSES:
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).exclude(
            status=InvoicePaymentAttempt.Status.PAID,
        ).update(
            status=InvoicePaymentAttempt.Status.REVIEW,
            provider_reference=provider_reference,
            api_response=confirmed,
        )
    elif status == 'cancelled':
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).exclude(
            status=InvoicePaymentAttempt.Status.PAID,
        ).update(
            status=InvoicePaymentAttempt.Status.FAILED,
            provider_reference=provider_reference,
            api_response=confirmed,
        )
    else:
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).exclude(
            status__in=(InvoicePaymentAttempt.Status.PAID, InvoicePaymentAttempt.Status.FAILED),
        ).update(
            status=InvoicePaymentAttempt.Status.PENDING,
            provider_reference=provider_reference,
            api_response=confirmed,
        )
    return InvoicePaymentAttempt.objects.get(pk=attempt.pk)


def process_invoice_update(notification):
    try:
        attempt = InvoicePaymentAttempt.objects.get(
            provider=InvoicePaymentAttempt.Provider.PAYNOW,
            reference_code=notification['reference'],
        )
    except (KeyError, ValueError, InvoicePaymentAttempt.DoesNotExist) as error:
        raise PaynowError('Unknown Paynow invoice transaction.') from error

    status, notified_reference, poll_url = _check_invoice_status(notification, attempt)
    if status not in PAID_STATUSES | REVIEW_STATUSES | {'cancelled'}:
        return
    if attempt.poll_url and attempt.poll_url != poll_url:
        raise PaynowError('Paynow invoice polling URL does not match.')
    confirmed = _post(poll_url, {})
    confirmed_status, provider_reference, confirmed_poll_url = _check_invoice_status(
        confirmed,
        attempt,
    )
    if (
        provider_reference != notified_reference
        or confirmed_poll_url != poll_url
        or (
            attempt.provider_reference
            and attempt.provider_reference != provider_reference
        )
    ):
        raise PaynowError('Paynow invoice status confirmation did not match.')
    if confirmed_status not in PAID_STATUSES | REVIEW_STATUSES | {'cancelled'}:
        raise PaynowError('Paynow invoice status confirmation is not final.')

    attempt.poll_url = poll_url
    attempt.provider_reference = provider_reference
    attempt.api_response = confirmed
    attempt.save(update_fields=(
        'poll_url', 'provider_reference', 'api_response', 'updated_at',
    ))
    if confirmed_status in PAID_STATUSES:
        confirm_invoice_payment(attempt.pk, provider_reference)
    elif confirmed_status in REVIEW_STATUSES:
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).exclude(
            status=InvoicePaymentAttempt.Status.PAID,
        ).update(status=InvoicePaymentAttempt.Status.REVIEW)
    elif confirmed_status == 'cancelled':
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).exclude(
            status=InvoicePaymentAttempt.Status.PAID,
        ).update(status=InvoicePaymentAttempt.Status.FAILED)
