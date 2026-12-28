from decimal import Decimal
import json
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.courses.models import Course
from apps.finance.models import Payment
from apps.payments.models import FirstApplicationDeposit, InvoicePaymentAttempt
from apps.payments.settlement import confirm_invoice_payment
from apps.payments.tests import CHECKOUT_URL, KEY, POLL_URL, ProviderResponse, signed_message

from .models import CourseEnrollment, CreditEntry, DepositInvoice
from .services import available_credit, course_balance_invoice, ensure_student, select_course


class CoursePaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='learner', password='example-test-password')
        self.student = ensure_student(self.user)
        self.course = self.make_course('First course', '80.00')

    def make_course(self, name, fee):
        return Course.objects.create(
            name=name, short_description='Course', description='Course',
            duration_days=1, fee=Decimal(fee), published=True,
        )

    def attempt(self, invoice):
        return InvoicePaymentAttempt.objects.create(
            invoice=invoice,
            student=self.student,
            provider='ecocash',
            amount=invoice.balance_due,
            currency='USD',
            client_correlator=uuid4().hex,
            reference_code=uuid4().hex,
            status='pending',
        )

    def test_deposit_then_balance_activates_once(self):
        enrollment = select_course(self.user, self.course.pk)
        deposit = DepositInvoice.objects.get(student=self.student)
        self.assertEqual(deposit.invoice.total_amount, Decimal('10.00'))
        self.assertEqual(enrollment.amount_paid, Decimal('0.00'))
        attempt = self.attempt(deposit.invoice)
        payment = confirm_invoice_payment(attempt.pk, 'deposit-provider-ref')
        self.assertEqual(confirm_invoice_payment(attempt.pk, 'deposit-provider-ref'), payment)
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.amount_paid, Decimal('10.00'))
        self.assertEqual(enrollment.balance, Decimal('70.00'))
        self.assertEqual(enrollment.status, 'pending')
        self.assertEqual(CreditEntry.objects.filter(payment=payment).count(), 1)

        invoice = course_balance_invoice(self.user, enrollment.pk)
        self.assertEqual(invoice.total_amount, Decimal('70.00'))
        attempt = self.attempt(invoice)
        confirm_invoice_payment(attempt.pk, 'balance-provider-ref')
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.status, 'active')
        self.assertEqual(enrollment.balance, Decimal('0.00'))
        self.assertEqual(Payment.objects.filter(status='confirmed').count(), 2)

    def test_small_course_carries_credit_forward(self):
        cheap = self.make_course('Small course', '6.00')
        enrollment = select_course(self.user, cheap.pk)
        invoice = DepositInvoice.objects.get(student=self.student).invoice
        confirm_invoice_payment(self.attempt(invoice).pk, 'small-course-ref')
        enrollment.refresh_from_db()
        self.assertEqual(enrollment.status, 'active')
        self.assertEqual(enrollment.amount_paid, Decimal('6.00'))
        self.assertEqual(available_credit(self.student), Decimal('4.00'))

        second = select_course(self.user, self.course.pk)
        self.assertEqual(second.amount_paid, Decimal('4.00'))
        self.assertEqual(second.balance, Decimal('76.00'))
        self.assertEqual(available_credit(self.student), Decimal('0.00'))
        self.assertEqual(DepositInvoice.objects.filter(student=self.student).count(), 1)

    def test_switch_moves_credit_without_duplicating_it(self):
        first = select_course(self.user, self.course.pk)
        invoice = DepositInvoice.objects.get(student=self.student).invoice
        attempt = self.attempt(invoice)
        with self.assertRaises(ValidationError):
            select_course(self.user, self.make_course('Second course', '40.00').pk)
        confirm_invoice_payment(attempt.pk, 'switch-ref')
        second_course = Course.objects.get(name='Second course')
        second = select_course(self.user, second_course.pk)
        first.refresh_from_db()
        self.assertEqual(first.status, CourseEnrollment.Status.SWITCHED)
        self.assertEqual(first.amount_paid, Decimal('0.00'))
        self.assertEqual(second.amount_paid, Decimal('10.00'))
        self.assertEqual(available_credit(self.student), Decimal('0.00'))

    def test_failed_attempt_does_not_create_credit(self):
        enrollment = select_course(self.user, self.course.pk)
        invoice = DepositInvoice.objects.get(student=self.student).invoice
        attempt = self.attempt(invoice)
        attempt.status = 'failed'
        attempt.save(update_fields=('status',))
        self.assertIsNone(confirm_invoice_payment(attempt.pk, 'failed-ref'))
        self.assertFalse(CreditEntry.objects.exists())
        self.assertEqual(enrollment.balance, Decimal('80.00'))

    def test_late_success_does_not_credit_or_conflict_with_retry(self):
        select_course(self.user, self.course.pk)
        invoice = DepositInvoice.objects.get(student=self.student).invoice
        failed = self.attempt(invoice)
        failed.status = 'failed'
        failed.save(update_fields=('status',))
        retry = self.attempt(invoice)
        self.assertIsNone(confirm_invoice_payment(failed.pk, 'late-ref'))
        failed.refresh_from_db()
        retry.refresh_from_db()
        self.assertTrue(failed.late_success)
        self.assertEqual(retry.status, 'pending')
        self.assertFalse(CreditEntry.objects.exists())

    def test_existing_legacy_deposit_requires_review_not_another_charge(self):
        FirstApplicationDeposit.objects.create(user=self.user)
        with self.assertRaisesMessage(ValidationError, 'financial review'):
            select_course(self.user, self.course.pk)
        self.assertFalse(DepositInvoice.objects.exists())
        self.assertFalse(Payment.objects.exists())


@override_settings(
    PAYNOW_DEPOSIT_ENABLED=True, PAYNOW_MODE='test', PAYNOW_CURRENCY='USD',
    PAYNOW_INTEGRATION_ID='123', PAYNOW_INTEGRATION_KEY=KEY,
    PAYNOW_RETURN_URL='https://college.example/return/',
    PAYNOW_RESULT_URL='https://college.example/payments/paynow/result/',
    ECOCASH_ENABLED=True, ECOCASH_ENV='sandbox',
    ECOCASH_BASE_URL='https://developers.ecocash.co.zw/sandbox/payment/v1',
    ECOCASH_USERNAME='test-user', ECOCASH_PASSWORD='test-password',
    ECOCASH_MERCHANT_CODE='001535', ECOCASH_MERCHANT_NUMBER='788732685',
    ECOCASH_MERCHANT_PIN='0000', ECOCASH_MERCHANT_NAME='Test Merchant',
    ECOCASH_TERMINAL_ID='TEST01', ECOCASH_COUNTRY_CODE='ZW', ECOCASH_LOCATION='Harare',
    ECOCASH_NOTIFY_URL='https://college.example/payments/ecocash/notify',
    SECURE_SSL_REDIRECT=False,
)
class StudentCheckoutTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(
            name='Practical computing', short_description='Learn', description='Learn',
            duration_days=1, fee=Decimal('80.00'), published=True,
        )
        response = self.client.post(reverse('accounts:register'), {
            'username': 'new-student', 'first_name': 'New', 'last_name': 'Student',
            'email': 'new@example.test', 'password1': 'strong-password-92',
            'password2': 'strong-password-92',
        })
        self.assertRedirects(response, reverse('student:dashboard'))
        self.user = User.objects.get(username='new-student')
        self.client.post(reverse('student:choose-course', args=(self.course.pk,)))
        self.enrollment = CourseEnrollment.objects.get(student__user=self.user)
        self.invoice = DepositInvoice.objects.get(student__user=self.user).invoice

    def test_paynow_deposit_requires_verified_callback_and_is_idempotent(self):
        initiation = signed_message([
            ('status', 'Ok'), ('browserurl', CHECKOUT_URL), ('pollurl', POLL_URL),
        ])
        with patch('apps.payments.paynow.requests.post', return_value=ProviderResponse(initiation)):
            response = self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)), {'provider': 'paynow'},
            )
        self.assertEqual(response.url, CHECKOUT_URL)
        attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
        self.assertEqual(self.enrollment.amount_paid, Decimal('0.00'))
        self.client.get(reverse('payments:invoice-checkout', args=(self.invoice.pk,)))
        self.assertEqual(self.enrollment.amount_paid, Decimal('0.00'))
        notification = signed_message([
            ('reference', attempt.reference_code), ('paynowreference', 'PN-DEPOSIT-1'),
            ('amount', '10.00'), ('status', 'Paid'), ('pollurl', POLL_URL),
        ])
        with patch('apps.payments.paynow.requests.post', return_value=ProviderResponse(notification)):
            for _ in range(2):
                result = self.client.post(
                    reverse('payments:paynow-result'), notification,
                    content_type='application/x-www-form-urlencoded',
                )
                self.assertEqual(result.status_code, 200)
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.amount_paid, Decimal('10.00'))
        self.assertEqual(self.enrollment.balance, Decimal('70.00'))
        self.assertEqual(Payment.objects.filter(status='confirmed').count(), 1)

    def test_ecocash_deposit_requires_lookup_before_credit(self):
        def charge(url, **kwargs):
            payload = kwargs['json']
            return ProviderResponse(json.dumps({
                'clientCorrelator': payload['clientCorrelator'],
                'referenceCode': payload['referenceCode'], 'endUserId': payload['endUserId'],
                'ecocashReference': 'ECO-1', 'transactionOperationStatus': 'Charged',
                'responseCode': '00',
            }).encode())

        with patch('apps.payments.ecocash.requests.post', side_effect=charge):
            response = self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                {'provider': 'ecocash', 'mobile_number': '0773971366'},
            )
        self.assertEqual(response.status_code, 302)
        attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
        self.assertEqual(self.enrollment.amount_paid, Decimal('0.00'))
        lookup = ProviderResponse(json.dumps({
            'clientCorrelator': attempt.client_correlator,
            'referenceCode': attempt.reference_code,
            'endUserId': attempt.customer_ecocash_number, 'ecocashReference': 'ECO-1',
            'transactionOperationStatus': 'Charged', 'responseCode': '00',
        }).encode())
        with patch('apps.payments.ecocash.requests.get', return_value=lookup):
            response = self.client.post(reverse('payments:invoice-payment-refresh', args=(attempt.reference,)))
        self.assertEqual(response.status_code, 302)
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.amount_paid, Decimal('10.00'))
        self.assertEqual(self.enrollment.balance, Decimal('70.00'))

    def test_ecocash_nonfinal_lookup_remains_pending(self):
        attempt = InvoicePaymentAttempt.objects.create(
            invoice=self.invoice, student=self.enrollment.student, provider='ecocash',
            amount=Decimal('10.00'), currency='USD', customer_ecocash_number='0773971366',
            client_correlator=uuid4().hex, reference_code=uuid4().hex,
            provider_reference='ECO-PENDING', status='pending',
        )
        response_body = ProviderResponse(json.dumps({
            'clientCorrelator': attempt.client_correlator,
            'referenceCode': attempt.reference_code,
            'endUserId': attempt.customer_ecocash_number,
            'ecocashReference': 'ECO-PENDING',
            'transactionOperationStatus': 'Pending', 'responseCode': '01',
        }).encode())
        with patch('apps.payments.ecocash.requests.get', return_value=response_body):
            self.client.post(reverse('payments:invoice-payment-refresh', args=(attempt.reference,)))
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, 'pending')
        self.assertEqual(self.enrollment.amount_paid, Decimal('0.00'))

    def test_ecocash_callback_before_charge_response_does_not_regress_paid_status(self):
        def charge(url, **kwargs):
            payload = kwargs['json']
            attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
            confirm_invoice_payment(attempt.pk, 'ECO-RACE')
            return ProviderResponse(json.dumps({
                'clientCorrelator': payload['clientCorrelator'],
                'referenceCode': payload['referenceCode'], 'endUserId': payload['endUserId'],
                'ecocashReference': 'ECO-RACE', 'transactionOperationStatus': 'Charged',
                'responseCode': '00',
            }).encode())

        with patch('apps.payments.ecocash.requests.post', side_effect=charge):
            self.client.post(
                reverse('payments:invoice-checkout', args=(self.invoice.pk,)),
                {'provider': 'ecocash', 'mobile_number': '0773971366'},
            )
        attempt = InvoicePaymentAttempt.objects.get(invoice=self.invoice)
        self.assertEqual(attempt.status, 'paid')
        self.assertEqual(self.enrollment.amount_paid, Decimal('10.00'))
