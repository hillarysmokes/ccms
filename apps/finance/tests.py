from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, Permission, User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.admissions.models import Student

from .models import Invoice, InvoiceLine, Payment, PaymentAllocation, PaymentReversal
from .services import issue_invoice, record_manual_payment, reverse_payment


class FinanceTests(TestCase):
    def setUp(self):
        self.student_user = User.objects.create_user(
            username='finance-student',
            first_name='Fin',
            last_name='Student',
            password='strong-password-92',
        )
        self.student = Student.objects.create(
            user=self.student_user,
            student_id='CCFIN0001',
            phone='0771234567',
        )
        self.finance_user = User.objects.create_user(
            username='finance-officer',
            is_staff=True,
            password='strong-password-92',
        )
        finance_group, _ = Group.objects.get_or_create(name='Finance Officer')
        self.finance_user.groups.add(finance_group)
        self.invoice = Invoice.objects.create(
            student=self.student,
            due_date=date.today() + timedelta(days=14),
            created_by=self.finance_user,
        )
        InvoiceLine.objects.create(
            invoice=self.invoice,
            description='Course tuition',
            quantity=Decimal('1.00'),
            unit_price=Decimal('100.00'),
        )

    def test_payment_and_reversal_update_invoice_balance_and_status(self):
        issue_invoice(self.invoice.pk, self.finance_user)
        payment = record_manual_payment(
            self.invoice.pk,
            Decimal('60.00'),
            'cash',
            self.finance_user,
        )

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'partially_paid')
        self.assertEqual(self.invoice.paid_amount, Decimal('60.00'))
        self.assertEqual(self.invoice.balance_due, Decimal('40.00'))

        reversal = reverse_payment(
            payment.pk,
            self.invoice.pk,
            Decimal('10.00'),
            'Cash entry corrected.',
            self.finance_user,
        )

        self.invoice.refresh_from_db()
        self.assertIsInstance(reversal, PaymentReversal)
        self.assertEqual(self.invoice.paid_amount, Decimal('50.00'))
        self.assertEqual(self.invoice.balance_due, Decimal('50.00'))
        self.assertEqual(self.invoice.status, 'partially_paid')
        with self.assertRaises(ValidationError):
            payment.save()
        with self.assertRaises(ValidationError):
            payment.allocations.first().delete()

    def test_manual_payment_external_reference_is_idempotent(self):
        issue_invoice(self.invoice.pk, self.finance_user)

        payment = record_manual_payment(
            self.invoice.pk,
            Decimal('25.00'),
            'bank_transfer',
            self.finance_user,
            external_reference='BANK-REF-001',
        )
        repeated = record_manual_payment(
            self.invoice.pk,
            Decimal('25.00'),
            'bank_transfer',
            self.finance_user,
            external_reference='BANK-REF-001',
        )

        self.assertEqual(payment.pk, repeated.pk)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(PaymentAllocation.objects.count(), 1)

    def test_invalid_payments_are_rejected_without_changing_balance(self):
        issue_invoice(self.invoice.pk, self.finance_user)

        for amount in (Decimal('101.00'), Decimal('10.005')):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                record_manual_payment(
                    self.invoice.pk,
                    amount,
                    'cash',
                    self.finance_user,
                )

        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.paid_amount, Decimal('0.00'))
        self.assertEqual(Payment.objects.count(), 0)

    def test_allocations_cannot_exceed_payment_amount(self):
        issue_invoice(self.invoice.pk, self.finance_user)
        payment = Payment.objects.create(
            method='cash',
            status='confirmed',
            amount=Decimal('50.00'),
            currency='USD',
            recorded_by=self.finance_user,
        )

        with self.assertRaises(ValidationError):
            PaymentAllocation.objects.create(
                payment=payment,
                invoice=self.invoice,
                amount=Decimal('50.01'),
            )

    def test_finance_view_permission_does_not_allow_financial_changes(self):
        read_only_user = User.objects.create_user(
            username='finance-reader',
            is_staff=True,
            password='strong-password-92',
        )
        read_only_user.user_permissions.add(
            Permission.objects.get(codename='view_invoice')
        )
        self.client.force_login(read_only_user)

        self.assertEqual(
            self.client.get(reverse('finance:invoice-list')).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse('finance:payment-record', args=(self.invoice.pk,))
            ).status_code,
            403,
        )

    def test_student_finance_pages_only_show_owned_invoices_and_receipts(self):
        issue_invoice(self.invoice.pk, self.finance_user)
        payment = record_manual_payment(
            self.invoice.pk,
            Decimal('30.00'),
            'cash',
            self.finance_user,
        )
        other_user = User.objects.create_user(username='other-student')
        other_student = Student.objects.create(
            user=other_user,
            student_id='CCFIN0002',
            phone='0777654321',
        )
        other_invoice = Invoice.objects.create(
            student=other_student,
            due_date=date.today() + timedelta(days=14),
            created_by=self.finance_user,
        )
        InvoiceLine.objects.create(
            invoice=other_invoice,
            description='Other tuition',
            unit_price=Decimal('50.00'),
        )
        issue_invoice(other_invoice.pk, self.finance_user)
        other_payment = record_manual_payment(
            other_invoice.pk,
            Decimal('20.00'),
            'cash',
            self.finance_user,
        )

        self.client.force_login(self.student_user)
        response = self.client.get(reverse('finance:student-invoice-list'))
        self.assertContains(response, self.invoice.invoice_number)
        self.assertNotContains(response, other_invoice.invoice_number)
        invoice_pdf = self.client.get(
            reverse('finance:invoice-pdf', args=(self.invoice.pk,))
        )
        self.assertEqual(invoice_pdf.status_code, 200)
        self.assertEqual(invoice_pdf['Content-Type'], 'application/pdf')
        self.assertEqual(
            self.client.get(
                reverse('finance:invoice-pdf', args=(other_invoice.pk,))
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('finance:receipt', args=(payment.pk,))).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse('finance:receipt', args=(other_payment.pk,))
            ).status_code,
            403,
        )

# Create your tests here.
