import json
import logging
import re
from datetime import timedelta
from urllib.parse import quote, urlsplit
from uuid import uuid4

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.admissions.models import Student
from apps.finance.models import Invoice

from .models import InvoicePaymentAttempt
from .settlement import confirm_invoice_payment


logger = logging.getLogger(__name__)
ACTIVE_STATUSES = (
    InvoicePaymentAttempt.Status.STARTING,
    InvoicePaymentAttempt.Status.PENDING,
    InvoicePaymentAttempt.Status.UNKNOWN,
    InvoicePaymentAttempt.Status.REVIEW,
)
FAILED_ERROR_CODES = {'E006', 'E010', 'E013'}
CALLBACK_RETRY_WINDOW = timedelta(seconds=10)
MAX_RESPONSE_BYTES = 16384


class EcoCashError(Exception):
    pass


class EcoCashTransportError(EcoCashError):
    pass


def normalize_ecocash_number(value):
    digits = re.sub(r'[\s()+-]', '', value or '')
    if re.fullmatch(r'07[78]\d{7}', digits):
        return digits
    if re.fullmatch(r'7[78]\d{7}', digits):
        return f'0{digits}'
    if re.fullmatch(r'2637[78]\d{7}', digits):
        return f'0{digits[3:]}'
    raise ValidationError('Enter a valid Zimbabwean Econet mobile number (077 or 078).')


def _base_url():
    value = settings.ECOCASH_BASE_URL.rstrip('/')
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme == 'https'
            and parsed.hostname == 'developers.ecocash.co.zw'
            and parsed.port in (None, 443)
            and parsed.username is None
            and parsed.password is None
            and not parsed.query
            and not parsed.fragment
            and (
                settings.ECOCASH_ENV != 'sandbox'
                or parsed.path == '/sandbox/payment/v1'
            )
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValidationError('EcoCash API base URL is invalid.')
    return value


def checkout_configured():
    if (
        not settings.ECOCASH_ENABLED
        or settings.ECOCASH_ENV != 'sandbox'
        or not all((
            settings.ECOCASH_USERNAME,
            settings.ECOCASH_PASSWORD,
            settings.ECOCASH_MERCHANT_CODE,
            settings.ECOCASH_MERCHANT_NUMBER,
            settings.ECOCASH_MERCHANT_PIN,
            settings.ECOCASH_MERCHANT_NAME,
            settings.ECOCASH_TERMINAL_ID,
        ))
    ):
        return False
    try:
        _base_url()
        if settings.ECOCASH_NOTIFY_URL:
            parts = urlsplit(settings.ECOCASH_NOTIFY_URL)
            if (
                parts.scheme != 'https'
                or not parts.hostname
                or parts.username is not None
                or parts.password is not None
                or parts.port not in (None, 443)
                or parts.query
                or parts.fragment
            ):
                return False
    except (ValueError, ValidationError):
        return False
    return True


def _request(method, path, payload=None):
    url = f'{_base_url()}/{path.lstrip("/")}'
    request = getattr(requests, method)
    kwargs = {
        'auth': (settings.ECOCASH_USERNAME, settings.ECOCASH_PASSWORD),
        'headers': {'Accept': 'application/json'},
        'timeout': (5, 15),
        'allow_redirects': False,
        'stream': True,
    }
    if payload is not None:
        kwargs.update(json=payload, headers={
            'Accept': 'application/json',
            'Content-Type': 'application/json',
        })
    try:
        with request(url, **kwargs) as response:
            content = bytearray()
            for chunk in response.iter_content(chunk_size=4096):
                content.extend(chunk)
                if len(content) > MAX_RESPONSE_BYTES:
                    raise EcoCashError('EcoCash response exceeded the size limit.')
            try:
                body = json.loads(content.decode('utf-8')) if content else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                body = {'responseText': content.decode('utf-8', errors='replace')}
            if not isinstance(body, dict):
                raise EcoCashError('EcoCash returned an invalid response.')
            return response.status_code, body
    except requests.Timeout as error:
        raise EcoCashTransportError('EcoCash request timed out.') from error
    except requests.RequestException as error:
        raise EcoCashTransportError('Could not contact EcoCash.') from error


def _notify_url(attempt):
    if not settings.ECOCASH_NOTIFY_URL:
        return ''
    return f'{settings.ECOCASH_NOTIFY_URL.rstrip("/")}/{attempt.reference}/'


def _api_amount(amount):
    return float(amount)


@transaction.atomic
def _save_attempt_response(attempt_id, status, api_response):
    attempt = InvoicePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
    if attempt.status in (InvoicePaymentAttempt.Status.PAID, InvoicePaymentAttempt.Status.FAILED):
        return attempt
    attempt.status = status
    attempt.api_response = api_response
    attempt.save(update_fields=('status', 'api_response', 'updated_at'))
    return attempt


def start_invoice_checkout(invoice_id, user, customer_number):
    if not checkout_configured():
        raise ValidationError('EcoCash sandbox checkout is not configured.')
    customer_number = normalize_ecocash_number(customer_number)

    with transaction.atomic():
        Student.objects.select_for_update().get(user=user, invoices__pk=invoice_id)
        invoice = Invoice.objects.select_for_update().select_related('student').get(
            pk=invoice_id,
            student__user=user,
        )
        if invoice.status in {'draft', 'cancelled'} or invoice.balance_due <= 0:
            raise ValidationError('This invoice is not available for online payment.')
        if invoice.currency not in {'USD', 'ZWG'}:
            raise ValidationError('EcoCash supports USD and ZWG invoices only.')
        active = invoice.online_payment_attempts.filter(status__in=ACTIVE_STATUSES).first()
        if active:
            if active.provider == InvoicePaymentAttempt.Provider.ECOCASH:
                return active
            raise ValidationError('Another payment attempt for this invoice is unresolved.')
        try:
            with transaction.atomic():
                attempt = InvoicePaymentAttempt.objects.create(
                    invoice=invoice,
                    student=invoice.student,
                    provider=InvoicePaymentAttempt.Provider.ECOCASH,
                    amount=invoice.balance_due,
                    currency=invoice.currency,
                    customer_ecocash_number=customer_number,
                    client_correlator=uuid4().hex,
                    reference_code=f'CCMS-{uuid4().hex.upper()}',
                    status=InvoicePaymentAttempt.Status.STARTING,
                )
        except IntegrityError:
            active = invoice.online_payment_attempts.filter(status__in=ACTIVE_STATUSES).first()
            if active:
                return active
            raise ValidationError('A payment attempt could not be created.')

    payload = {
        'clientCorrelator': attempt.client_correlator,
        'referenceCode': attempt.reference_code,
        'tranType': 'MER',
        'endUserId': attempt.customer_ecocash_number,
        'paymentAmount': {
            'charginginformation': {
                'amount': _api_amount(attempt.amount),
                'currency': attempt.currency,
                'description': invoice.invoice_number,
            },
            'chargeMetaData': {
                'channel': 'WEB',
                'purchaseCategoryCode': 'Online Payment',
                'onBeHalfOf': 'ECOCASH',
            },
        },
        'merchantCode': settings.ECOCASH_MERCHANT_CODE,
        'merchantPin': settings.ECOCASH_MERCHANT_PIN,
        'merchantNumber': settings.ECOCASH_MERCHANT_NUMBER,
        'countryCode': settings.ECOCASH_COUNTRY_CODE,
        'terminalID': settings.ECOCASH_TERMINAL_ID,
        'location': settings.ECOCASH_LOCATION,
        'superMerchantName': 'ECOCASH',
        'merchantName': settings.ECOCASH_MERCHANT_NAME,
    }
    notify_url = _notify_url(attempt)
    if notify_url:
        payload['notifyUrl'] = notify_url

    try:
        http_status, body = _request('post', '/transactions/amount/', payload)
    except EcoCashTransportError:
        InvoicePaymentAttempt.objects.filter(
            pk=attempt.pk, status=InvoicePaymentAttempt.Status.STARTING,
        ).update(
            status=InvoicePaymentAttempt.Status.UNKNOWN,
            updated_at=timezone.now(),
        )
        logger.warning('EcoCash charge outcome is unknown for attempt %s.', attempt.pk)
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)
    except EcoCashError:
        InvoicePaymentAttempt.objects.filter(
            pk=attempt.pk, status=InvoicePaymentAttempt.Status.STARTING,
        ).update(
            status=InvoicePaymentAttempt.Status.REVIEW,
            updated_at=timezone.now(),
        )
        logger.warning('EcoCash returned an unreadable response for attempt %s.', attempt.pk)
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)

    expected = (
        body.get('clientCorrelator') == attempt.client_correlator
        and body.get('referenceCode') == attempt.reference_code
        and body.get('endUserId') == attempt.customer_ecocash_number
    )
    provider_reference = body.get('ecocashReference')
    with transaction.atomic():
        attempt = InvoicePaymentAttempt.objects.select_for_update().get(pk=attempt.pk)
        if attempt.status != InvoicePaymentAttempt.Status.STARTING:
            return attempt
        if (
            http_status == 200
            and expected
            and body.get('transactionOperationStatus') == 'Charged'
            and body.get('responseCode') == '00'
            and isinstance(provider_reference, str)
            and provider_reference
        ):
            attempt.provider_reference = provider_reference
            attempt.status = InvoicePaymentAttempt.Status.PENDING
        elif body.get('statusCode') in FAILED_ERROR_CODES:
            attempt.status = InvoicePaymentAttempt.Status.FAILED
        else:
            attempt.status = InvoicePaymentAttempt.Status.REVIEW
        attempt.api_response = body
        try:
            with transaction.atomic():
                attempt.save(update_fields=(
                    'provider_reference', 'status', 'api_response', 'updated_at',
                ))
        except IntegrityError:
            attempt.refresh_from_db()
            attempt.status = InvoicePaymentAttempt.Status.REVIEW
            attempt.api_response = body
            attempt.save(update_fields=('status', 'api_response', 'updated_at'))
            logger.exception('EcoCash reference collision for attempt %s.', attempt.pk)
    if attempt.status == InvoicePaymentAttempt.Status.REVIEW:
        logger.warning(
            'EcoCash charge requires reconciliation for attempt %s (HTTP %s).',
            attempt.pk,
            http_status,
        )
    return attempt


def refresh_invoice_checkout(attempt_id, *, callback=False):
    if not checkout_configured():
        raise ValidationError('EcoCash sandbox checkout is not configured.')
    with transaction.atomic():
        attempt = InvoicePaymentAttempt.objects.select_for_update().get(
            pk=attempt_id,
            provider=InvoicePaymentAttempt.Provider.ECOCASH,
        )
        if attempt.status == InvoicePaymentAttempt.Status.PAID or (
            attempt.status == InvoicePaymentAttempt.Status.FAILED and not callback
        ):
            return attempt
        now = timezone.now()
        if (
            callback
            and attempt.last_checked_at
            and now - attempt.last_checked_at < CALLBACK_RETRY_WINDOW
        ):
            return attempt
        attempt.last_checked_at = now
        attempt.save(update_fields=('last_checked_at', 'updated_at'))

    path = (
        f'/{quote(attempt.customer_ecocash_number, safe="")}'
        f'/transactions/amount/{quote(attempt.client_correlator, safe="")}'
    )
    try:
        http_status, body = _request('get', path)
    except EcoCashTransportError:
        logger.warning('EcoCash lookup failed for attempt %s.', attempt.pk)
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)
    except EcoCashError:
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).update(
            status=InvoicePaymentAttempt.Status.REVIEW,
            updated_at=timezone.now(),
        )
        logger.warning('EcoCash lookup response was invalid for attempt %s.', attempt.pk)
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)

    if http_status == 404 or body.get('statusCode') == 'E008':
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)
    if http_status != 200:
        logger.warning(
            'EcoCash lookup requires reconciliation for attempt %s (HTTP %s).',
            attempt.pk,
            http_status,
        )
        if http_status in {400, 401, 422}:
            InvoicePaymentAttempt.objects.filter(pk=attempt.pk).update(
                status=InvoicePaymentAttempt.Status.REVIEW,
                api_response=body,
                updated_at=timezone.now(),
            )
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)

    expected = (
        body.get('clientCorrelator') == attempt.client_correlator
        and body.get('referenceCode') == attempt.reference_code
        and body.get('endUserId') == attempt.customer_ecocash_number
        and isinstance(body.get('ecocashReference'), str)
        and bool(body.get('ecocashReference'))
    )
    if not expected:
        _save_attempt_response(
            attempt.pk,
            InvoicePaymentAttempt.Status.REVIEW,
            body,
        )
        logger.error('EcoCash lookup did not match attempt %s.', attempt.pk)
        return InvoicePaymentAttempt.objects.get(pk=attempt.pk)

    if (
        body.get('transactionOperationStatus') == 'Charged'
        and body.get('responseCode') == '00'
    ):
        provider_reference = body['ecocashReference']
        if (
            attempt.provider_reference
            and attempt.provider_reference != provider_reference
        ):
            _save_attempt_response(
                attempt.pk,
                InvoicePaymentAttempt.Status.REVIEW,
                body,
            )
            logger.error('EcoCash reference changed for attempt %s.', attempt.pk)
            return InvoicePaymentAttempt.objects.get(pk=attempt.pk)
        attempt.api_response = body
        attempt.provider_reference = provider_reference
        attempt.save(update_fields=(
            'provider_reference', 'api_response', 'updated_at',
        ))
        confirm_invoice_payment(attempt.pk, provider_reference)
    else:
        _save_attempt_response(
            attempt.pk,
            InvoicePaymentAttempt.Status.PENDING,
            body,
        )
    return InvoicePaymentAttempt.objects.get(pk=attempt.pk)
