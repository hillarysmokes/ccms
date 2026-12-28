import hashlib
from datetime import date, time, timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode

import requests
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.admissions.models import Application, RegistrationDraft
from apps.admissions.services import review_application
from apps.courses.models import Course, Intake
from apps.finance.models import Payment, PaymentAllocation
from apps.website.models import CourseCategory

from .models import FirstApplicationDeposit, PaynowAttempt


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

    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_content(self, chunk_size):
        yield self.content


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
