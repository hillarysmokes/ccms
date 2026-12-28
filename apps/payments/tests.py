import hashlib
import json
from datetime import date, time, timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

import requests
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.admissions.models import Application, RegistrationDraft, Student
from apps.admissions.services import review_application
from apps.courses.models import Course, Intake
from apps.finance.models import Invoice, InvoiceLine, Payment, PaymentAllocation
from apps.finance.services import issue_invoice
from apps.website.models import CourseCategory

from .ecocash import normalize_ecocash_number
from .models import FirstApplicationDeposit, InvoicePaymentAttempt, PaynowAttempt


KEY = 'test-integration-key'
POLL_URL = 'https://www.paynow.co.zw/interface/checkpayment/?guid=test'
CHECKOUT_URL = 'https://www.paynow.co.zw/payment/checkout/test'


def signed_message(fields):
    digest = hashlib.sha512(
        (''.join(value for _, value in fields) + KEY).encode()
    ).hexdigest().upper()
    return urlencode([*fields, ('hash', digest)]).encode()


class ProviderResponse:
    status_code = 200

    def __init__(self, content, status_code=200):
        self.content = content
        self.status_code = status_code

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size):
        yield self.content


@override_settings(
    ECOCASH_ENABLED=True,
    ECOCASH_ENV='sandbox',
    ECOCASH_BASE_URL='https://developers.ecocash.co.zw/sandbox/payment/v1',
    ECOCASH_USERNAME='sandbox-user',
    ECOCASH_PASSWORD='sandbox-password',
    ECOCASH_MERCHANT_CODE='001535',
    ECOCASH_MERCHANT_NUMBER='788732685',
    ECOCASH_MERCHANT_PIN='0000',
    ECOCASH_MERCHANT_NAME='Clyix Test Merchant',
    ECOCASH_TERMINAL_ID='SANDBOX01',
    ECOCASH_COUNTRY_CODE='ZW',
    ECOCASH_LOCATION='Harare',
    ECOCASH_NOTIFY_URL='https://college.example/payments/ecocash/notify',
    SECURE_SSL_REDIRECT=False,
)
class EcoCashInvoiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='ecocash-student',
            password='example-test-password',
        )
        self.student = Student.objects.create(
            user=self.user,
            student_id='CCECO0001',
            phone='0771234567',
        )
        self.invoice = Invoice.objects.create(
            student=self.student,
            due_date=date.today() + timedelta(days=14),
            created_by=self.user,
        )
        InvoiceLine.objects.create(
            invoice=self.invoice,
            description='Course tuition',
            unit_price=Decimal('100.00'),
        )
        issue_invoice(self.invoice.pk, self.user)
        self.client.force_login(self.user)

    def start(self, phone='0773971366'):
        def charge(url, **kwargs):
            payload = kwargs['json']
            self.charge_payload = payload
            return ProviderResponse(json.dumps({
                'clientCorrelator': payload['clientCorrelator'],
                'referenceCode': payload['referenceCode'],
                'endUserId': payload['endUserId'],
                'ecocashReference': 'MP260508.1439.T0782584',
                'transactionOperationStatus': 'Charged',
                'responseCode': '00',
            }).encode())

        with patch('apps.payments.ecocash.requests.post', side_effect=charge) as post:
            response = self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                {'provider': 'ecocash', 'mobile_number': phone},
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(post.call_count, 1)
        attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
        return attempt, post

    def lookup_response(self, attempt, **overrides):
        result = {
            'clientCorrelator': attempt.client_correlator,
            'referenceCode': attempt.reference_code,
            'endUserId': attempt.customer_ecocash_number,
            'ecocashReference': 'MP260508.1439.T0782584',
            'transactionOperationStatus': 'Charged',
            'responseCode': '00',
        }
        result.update(overrides)
        return ProviderResponse(json.dumps(result).encode())

    def test_mobile_validation_and_normalization(self):
        self.assertEqual(normalize_ecocash_number('773971366'), '0773971366')
        self.assertEqual(normalize_ecocash_number('+263 77 397 1366'), '0773971366')
        for value in ('0711234567', '077123456', '07712345678', '263771234567890'):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                normalize_ecocash_number(value)
        with patch('apps.payments.ecocash.requests.post') as post:
            response = self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                {'provider': 'ecocash', 'mobile_number': '0711234567'},
            )
        self.assertEqual(response.status_code, 200)
        post.assert_not_called()
        self.assertFalse(InvoicePaymentAttempt.objects.exists())

    def test_charge_uses_documented_body_and_keeps_payment_pending(self):
        attempt, post = self.start()
        request = post.call_args
        self.assertEqual(
            request.kwargs['auth'],
            ('sandbox-user', 'sandbox-password'),
        )
        self.assertEqual(
            request.args[0],
            'https://developers.ecocash.co.zw/sandbox/payment/v1/transactions/amount/',
        )
        self.assertEqual(self.charge_payload['tranType'], 'MER')
        self.assertEqual(self.charge_payload['endUserId'], '0773971366')
        self.assertEqual(
            self.charge_payload['paymentAmount']['charginginformation'],
            {
                'amount': 100.0,
                'currency': 'USD',
                'description': self.invoice.invoice_number,
            },
        )
        self.assertEqual(
            self.charge_payload['notifyUrl'],
            f'https://college.example/payments/ecocash/notify/{attempt.reference}/',
        )
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.PENDING)
        self.assertEqual(attempt.api_response['responseCode'], '00')
        self.assertFalse(Payment.objects.exists())

    def test_provider_lookup_confirms_invoice_and_duplicate_callbacks_are_idempotent(self):
        attempt, _ = self.start()
        callback_url = reverse('payments:ecocash-notify', args=(attempt.reference,))
        with patch(
            'apps.payments.ecocash.requests.get',
            return_value=self.lookup_response(attempt),
        ) as lookup:
            response = self.client.post(
                callback_url,
                data=b'{"status":"untrusted-browser-value"}',
                content_type='application/json',
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(lookup.call_count, 1)
        attempt.refresh_from_db()
        self.invoice.refresh_from_db()
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.PAID)
        self.assertEqual(attempt.payment.method, 'ecocash')
        self.assertEqual(self.invoice.balance_due, Decimal('0.00'))
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(PaymentAllocation.objects.count(), 1)

        with patch('apps.payments.ecocash.requests.get') as repeated_lookup:
            response = self.client.post(callback_url, data=b'', content_type='application/json')
        self.assertEqual(response.status_code, 200)
        repeated_lookup.assert_not_called()
        self.assertEqual(Payment.objects.count(), 1)

    def test_callback_body_and_mismatched_lookup_cannot_credit_invoice(self):
        attempt, _ = self.start()
        forged_body = json.dumps({
            'clientCorrelator': attempt.client_correlator,
            'transactionOperationStatus': 'Charged',
            'responseCode': '00',
        }).encode()
        with patch(
            'apps.payments.ecocash.requests.get',
            return_value=self.lookup_response(attempt, endUserId='0770000000'),
        ):
            response = self.client.post(
                reverse('payments:ecocash-notify', args=(attempt.reference,)),
                data=forged_body,
                content_type='application/json',
            )
        self.assertEqual(response.status_code, 200)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.REVIEW)
        self.assertFalse(Payment.objects.exists())

    def test_pending_or_unverified_lookup_does_not_mark_invoice_paid(self):
        attempt, _ = self.start()
        pending = self.lookup_response(
            attempt,
            transactionOperationStatus='Pending',
            responseCode='01',
        )
        with patch('apps.payments.ecocash.requests.get', return_value=pending):
            response = self.client.post(
                reverse('payments:invoice-payment-refresh', args=(attempt.reference,)),
                follow=True,
            )
        self.assertEqual(response.status_code, 200)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.PENDING)
        self.assertFalse(Payment.objects.exists())

    def test_invoice_balance_mismatch_requires_review(self):
        attempt, _ = self.start()
        InvoicePaymentAttempt.objects.filter(pk=attempt.pk).update(
            amount=Decimal('99.00'),
        )
        with patch(
            'apps.payments.ecocash.requests.get',
            return_value=self.lookup_response(attempt),
        ):
            self.client.post(
                reverse('payments:invoice-payment-refresh', args=(attempt.reference,)),
            )
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.REVIEW)
        self.assertFalse(Payment.objects.exists())

    def test_documented_sandbox_failures_do_not_credit_invoice(self):
        cases = (
            ('1111', 'E010'),
            ('2222', 'E006'),
            ('9999', 'E013'),
        )
        for pin, code in cases:
            with self.subTest(pin=pin), override_settings(ECOCASH_MERCHANT_PIN=pin):
                body = {'statusCode': code, 'statusMessage': 'Sandbox test failure'}
                with patch(
                    'apps.payments.ecocash.requests.post',
                    return_value=ProviderResponse(json.dumps(body).encode(), 422),
                ):
                    response = self.client.post(
                        reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                        {'provider': 'ecocash', 'mobile_number': '0773971366'},
                    )
                self.assertEqual(response.status_code, 302)
                attempt = InvoicePaymentAttempt.objects.filter(
                    invoice=self.invoice,
                ).latest('created_at')
                self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.FAILED)
                self.assertFalse(Payment.objects.exists())

    def test_timeout_and_not_found_lookup_remain_unconfirmed(self):
        with patch(
            'apps.payments.ecocash.requests.post',
            side_effect=requests.Timeout,
        ):
            response = self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                {'provider': 'ecocash', 'mobile_number': '0773971366'},
            )
        self.assertEqual(response.status_code, 302)
        attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.UNKNOWN)
        with patch(
            'apps.payments.ecocash.requests.get',
            return_value=ProviderResponse(
                b'{"statusCode":"E008","statusMessage":"Transaction not found"}',
                404,
            ),
        ):
            self.client.post(
                reverse('payments:invoice-payment-refresh', args=(attempt.reference,)),
            )
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.UNKNOWN)
        self.assertFalse(Payment.objects.exists())

    def test_duplicate_correlators_are_rejected_by_database(self):
        attempt, _ = self.start()
        attempt.status = InvoicePaymentAttempt.Status.FAILED
        attempt.save(update_fields=('status',))
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                InvoicePaymentAttempt.objects.create(
                    invoice=self.invoice,
                    student=self.student,
                    provider=InvoicePaymentAttempt.Provider.ECOCASH,
                    amount=Decimal('100.00'),
                    currency='USD',
                    customer_ecocash_number='0773971366',
                    client_correlator=attempt.client_correlator,
                    reference_code=f'CCMS-{uuid4().hex.upper()}',
                )


@override_settings(
    PAYNOW_DEPOSIT_ENABLED=True,
    PAYNOW_MODE='test',
    PAYNOW_CURRENCY='USD',
    PAYNOW_INTEGRATION_ID='123',
    PAYNOW_INTEGRATION_KEY=KEY,
    PAYNOW_RETURN_URL='https://college.example/payments/deposit/checkout/',
    PAYNOW_RESULT_URL='https://college.example/payments/paynow/result/',
    SECURE_SSL_REDIRECT=False,
)
class PaynowDepositTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='applicant', password='example-test-password')
        self.reviewer = User.objects.create_user(username='reviewer', is_staff=True)
        category = CourseCategory.objects.create(name='Technology')
        self.course = Course.objects.create(
            name='Computing', category=category, short_description='Skills',
            description='Skills', duration_days=30, fee=Decimal('60.00'), published=True,
        )
        today = date.today()
        self.intake = Intake.objects.create(
            course=self.course, code='PAY-TEST', start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=60), training_days='Monday-Friday',
            start_time=time(9), end_time=time(12), venue='Online', max_capacity=5,
            application_open_date=today - timedelta(days=1),
            application_closing_date=today + timedelta(days=10),
            training_mode='online', status='open',
        )
        RegistrationDraft.objects.create(
            user=self.user, full_name='Test Applicant', email='test@example.test',
            phone='0771234567', selected_course=self.course, selected_intake=self.intake,
        )
        self.deposit = FirstApplicationDeposit.objects.create(user=self.user)
        self.client.force_login(self.user)

    def start(self):
        response = ProviderResponse(signed_message([
            ('status', 'Ok'), ('browserurl', CHECKOUT_URL), ('pollurl', POLL_URL),
        ]))
        with patch('apps.payments.paynow.requests.post', return_value=response) as post:
            result = self.client.post(reverse('payments:deposit-start'))
        self.assertEqual(result.status_code, 302)
        self.assertEqual(result.url, CHECKOUT_URL)
        post.assert_called_once()
        return PaynowAttempt.objects.get(deposit=self.deposit)

    def update_message(self, attempt, status='Paid', amount='10.00', poll_url=POLL_URL):
        return signed_message([
            ('reference', str(attempt.reference)), ('paynowreference', 'PN123'),
            ('amount', amount), ('status', status), ('pollurl', poll_url),
        ])

    def notify(self, message, poll_message=None):
        response = ProviderResponse(poll_message or message)
        with patch('apps.payments.paynow.requests.post', return_value=response):
            return self.client.post(
                reverse('payments:paynow-result'), message,
                content_type='application/x-www-form-urlencoded',
            )

    def test_initiation_is_idempotent_and_verified_deposit_is_credited(self):
        attempt = self.start()
        with patch('apps.payments.paynow.requests.post') as post:
            response = self.client.post(reverse('payments:deposit-start'))
        self.assertEqual(response.url, CHECKOUT_URL)
        post.assert_not_called()
        self.assertFalse(Payment.objects.exists())

        message = self.update_message(attempt)
        self.assertEqual(self.notify(message).status_code, 200)
        self.assertEqual(self.notify(message).status_code, 200)
        self.deposit.refresh_from_db()
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(self.deposit.payment.status, 'confirmed')
        response = self.client.post(reverse('admissions:apply'), {
            'selected_course': self.course.pk, 'selected_intake': self.intake.pk,
            'full_name': 'Test Applicant', 'email': 'test@example.test',
            'phone': '0771234567', 'submit_application': '1',
        })
        self.assertEqual(response.status_code, 302)
        application = Application.objects.get(user=self.user)
        student = review_application(application, self.reviewer, 'accepted')
        invoice = student.invoices.get(application=application)
        self.assertEqual(invoice.total_amount, Decimal('60.00'))
        self.assertEqual(invoice.balance_due, Decimal('50.00'))
        review_application(application, self.reviewer, 'accepted')
        self.assertEqual(PaymentAllocation.objects.count(), 1)

    def test_tampered_amount_bad_signature_and_untrusted_poll_are_rejected(self):
        attempt = self.start()
        valid = self.update_message(attempt)
        for message in (
            valid.replace(b'amount=10.00', b'amount=11.00'),
            self.update_message(attempt, amount='11.00'),
            self.update_message(attempt, poll_url='https://evil.example/'),
        ):
            self.assertEqual(self.notify(message).status_code, 503)
        self.assertFalse(Payment.objects.exists())

    def test_browser_return_and_failed_poll_do_not_confirm_payment(self):
        attempt = self.start()
        self.assertEqual(self.client.get(reverse('payments:deposit-checkout')).status_code, 200)
        paid = self.update_message(attempt)
        self.assertEqual(
            self.notify(paid, self.update_message(attempt, status='Created')).status_code,
            503,
        )
        self.assertFalse(Payment.objects.exists())
        self.deposit.refresh_from_db()
        self.assertIsNone(self.deposit.payment_id)

    def test_refund_marks_deposit_for_review_and_does_not_allow_repayment(self):
        attempt = self.start()
        self.assertEqual(self.notify(self.update_message(attempt)).status_code, 200)
        self.assertEqual(self.notify(self.update_message(attempt, status='Refunded')).status_code, 200)
        self.deposit.refresh_from_db()
        self.assertTrue(self.deposit.needs_review)
        with patch('apps.payments.paynow.requests.post') as post:
            self.client.post(reverse('payments:deposit-start'))
        post.assert_not_called()
        self.assertEqual(Payment.objects.count(), 1)

    def test_uncertain_initiation_blocks_blind_retries(self):
        with patch('apps.payments.paynow.requests.post', side_effect=requests.Timeout):
            response = self.client.post(reverse('payments:deposit-start'))
        self.assertRedirects(response, reverse('payments:deposit-checkout'))
        self.assertEqual(PaynowAttempt.objects.get().state, PaynowAttempt.State.UNKNOWN)
        with patch('apps.payments.paynow.requests.post') as post:
            self.client.post(reverse('payments:deposit-start'))
        post.assert_not_called()

    @override_settings(PAYNOW_DEPOSIT_ENABLED=False)
    def test_disabled_gateway_cannot_start(self):
        with patch('apps.payments.paynow.requests.post') as post:
            response = self.client.post(reverse('payments:deposit-start'))
        self.assertRedirects(response, reverse('payments:deposit-checkout'))
        post.assert_not_called()
        self.assertFalse(PaynowAttempt.objects.exists())


@override_settings(
    PAYNOW_DEPOSIT_ENABLED=True,
    PAYNOW_MODE='test',
    PAYNOW_CURRENCY='USD',
    PAYNOW_INTEGRATION_ID='123',
    PAYNOW_INTEGRATION_KEY=KEY,
    PAYNOW_RETURN_URL='https://college.example/payments/deposit/checkout/',
    PAYNOW_RESULT_URL='https://college.example/payments/paynow/result/',
    SECURE_SSL_REDIRECT=False,
)
class PaynowInvoiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='paynow-student',
            password='example-test-password',
        )
        student = Student.objects.create(
            user=self.user,
            student_id='CCPAY0001',
            phone='0771234567',
        )
        invoice = Invoice.objects.create(
            student=student,
            due_date=date.today() + timedelta(days=14),
            created_by=self.user,
        )
        InvoiceLine.objects.create(
            invoice=invoice,
            description='Course tuition',
            unit_price=Decimal('100.00'),
        )
        self.invoice = issue_invoice(invoice.pk, self.user)
        self.client.force_login(self.user)

    def test_paynow_invoice_checkout_and_signed_result_settle_invoice(self):
        initiation = signed_message([
            ('status', 'Ok'),
            ('browserurl', CHECKOUT_URL),
            ('pollurl', POLL_URL),
        ])
        with patch(
            'apps.payments.paynow.requests.post',
            return_value=ProviderResponse(initiation),
        ) as post:
            response = self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                {'provider': 'paynow'},
            )
        attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, CHECKOUT_URL)
        self.assertEqual(attempt.provider, InvoicePaymentAttempt.Provider.PAYNOW)
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.PENDING)
        post.assert_called_once()

        notification = signed_message([
            ('reference', attempt.reference_code),
            ('paynowreference', 'PN-INVOICE-123'),
            ('amount', '100.00'),
            ('status', 'Paid'),
            ('pollurl', POLL_URL),
        ])
        confirmed = ProviderResponse(notification)
        with patch('apps.payments.paynow.requests.post', return_value=confirmed):
            result = self.client.post(
                reverse('payments:paynow-result'),
                notification,
                content_type='application/x-www-form-urlencoded',
            )
        self.assertEqual(result.status_code, 200)
        attempt.refresh_from_db()
        self.invoice.refresh_from_db()
        self.assertEqual(attempt.status, InvoicePaymentAttempt.Status.PAID)
        self.assertEqual(attempt.payment.method, 'paynow')
        self.assertEqual(self.invoice.balance_due, Decimal('0.00'))
        self.assertEqual(Payment.objects.count(), 1)
