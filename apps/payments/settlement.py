import logging

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.admissions.models import Student
from apps.finance.models import Invoice, Payment, PaymentAllocation

from .models import InvoicePaymentAttempt


logger = logging.getLogger(__name__)


@transaction.atomic
def confirm_invoice_payment(attempt_id, provider_reference):
    student_id = InvoicePaymentAttempt.objects.values_list('student_id', flat=True).get(pk=attempt_id)
    Student.objects.select_for_update().get(pk=student_id)
    attempt = InvoicePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
    if attempt.status == InvoicePaymentAttempt.Status.PAID:
        return attempt.payment
    if attempt.status == InvoicePaymentAttempt.Status.FAILED:
        attempt.late_success = True
        attempt.save(update_fields=('late_success', 'updated_at'))
        logger.error('Previously failed payment attempt %s was later reported paid.', attempt.pk)
        return None

    invoice = Invoice.objects.select_for_update().get(pk=attempt.invoice_id)
    if (
        attempt.student_id != invoice.student_id
        or attempt.amount <= 0
        or attempt.currency != invoice.currency
        or invoice.status in {'draft', 'cancelled'}
        or invoice.balance_due != attempt.amount
        or not provider_reference
        or (
            attempt.provider_reference
            and attempt.provider_reference != provider_reference
        )
    ):
        attempt.status = InvoicePaymentAttempt.Status.REVIEW
        attempt.save(update_fields=('status', 'updated_at'))
        logger.error('Online invoice payment attempt %s failed settlement checks.', attempt.pk)
        return None

    try:
        with transaction.atomic():
            payment = Payment.objects.create(
                method=attempt.provider,
                status='confirmed',
                amount=attempt.amount,
                currency=attempt.currency,
                external_reference=f'{attempt.provider}:{provider_reference}',
                confirmed_at=timezone.now(),
            )
            PaymentAllocation.objects.create(
                payment=payment,
                invoice=invoice,
                amount=attempt.amount,
            )
            from apps.students.services import credit_invoice_payment

            credit_invoice_payment(invoice, payment)
    except (IntegrityError, ValidationError):
        attempt.status = InvoicePaymentAttempt.Status.REVIEW
        attempt.save(update_fields=('status', 'updated_at'))
        logger.exception('Online invoice payment attempt %s needs reconciliation.', attempt.pk)
        return None

    invoice.refresh_status()
    attempt.provider_reference = provider_reference
    attempt.payment = payment
    attempt.status = InvoicePaymentAttempt.Status.PAID
    attempt.save(update_fields=(
        'provider_reference', 'payment', 'status', 'updated_at',
    ))
    return payment
