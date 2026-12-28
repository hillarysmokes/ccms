from decimal import Decimal, InvalidOperation
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.models import AuditLog
from apps.courses.models import Intake

from .models import Invoice, InvoiceLine, Payment, PaymentAllocation, PaymentReversal


def _money(value):
    if isinstance(value, float):
        raise ValidationError('Enter monetary amounts as decimal values.')
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValidationError('Enter a valid monetary amount.') from error
    if not amount.is_finite():
        raise ValidationError('Enter a finite monetary amount.')
    try:
        rounded = amount.quantize(Decimal('0.01'))
    except InvalidOperation as error:
        raise ValidationError('Enter a valid monetary amount.') from error
    if amount != rounded:
        raise ValidationError('Monetary amounts cannot contain fractions of a cent.')
    return rounded


def _audit(actor, action, entity_type, entity_id, description, details=None):
    AuditLog.objects.create(
        user=actor,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        description=description,
        details=details or {},
    )


@transaction.atomic
def issue_invoice(invoice_id, actor):
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
    if invoice.status != 'draft':
        raise ValidationError('Only draft invoices can be issued.')
    total = invoice.total_amount
    if total <= 0:
        raise ValidationError('An invoice must have a positive balance before it is issued.')
    if not invoice.lines.exists():
        raise ValidationError('Add at least one invoice line before issuing the invoice.')
    if invoice.due_date < timezone.localdate():
        raise ValidationError('The due date cannot be in the past.')
    invoice.issued_at = timezone.now()
    invoice.status = 'unpaid'
    invoice.save(update_fields=('issued_at', 'status', 'updated_at'))
    _audit(
        actor,
        'invoice_generate',
        'Invoice',
        invoice.pk,
        'Invoice issued.',
        {'invoice_number': invoice.invoice_number, 'total': str(total)},
    )
    return invoice


@transaction.atomic
def issue_application_invoice(application_id, student, actor):
    from apps.admissions.models import Application

    application = Application.objects.select_for_update().select_related(
        'course',
    ).get(pk=application_id)
    from apps.payments.models import FirstApplicationDeposit
    from apps.payments.paynow import deposit_verified

    deposit = FirstApplicationDeposit.objects.select_for_update().filter(
        application=application,
    ).first()
    if deposit and (
        not deposit_verified(deposit) or application.course.fee < deposit.amount
    ):
        raise ValidationError('The application deposit requires financial reconciliation.')
    existing = Invoice.objects.select_for_update().filter(
        application=application,
    ).first()
    if existing:
        if existing.student_id != student.pk:
            raise ValidationError('The application invoice belongs to another student.')
        invoice = issue_invoice(existing.pk, actor) if existing.status == 'draft' else existing
    elif application.course.fee <= 0:
        return None
    else:
        invoice = Invoice.objects.create(
            student=student,
            application=application,
            description=f'Tuition for {application.course.name}',
            currency='USD',
            due_date=timezone.localdate() + timedelta(days=30),
            created_by=actor,
        )
        InvoiceLine.objects.create(
            invoice=invoice,
            description=f'{application.course.name} tuition',
            unit_price=application.course.fee,
        )
        invoice = issue_invoice(invoice.pk, actor)
    if deposit and not PaymentAllocation.objects.filter(
        payment=deposit.payment, invoice=invoice,
    ).exists():
        if invoice.status == 'cancelled' or invoice.balance_due < deposit.amount:
            raise ValidationError('The application deposit requires financial reconciliation.')
        PaymentAllocation.objects.create(
            payment=deposit.payment,
            invoice=invoice,
            amount=deposit.amount,
        )
        invoice.refresh_status()
        complete_application_enrollment(invoice.pk)
    return invoice


@transaction.atomic
def complete_application_enrollment(invoice_id):
    invoice = Invoice.objects.select_for_update().select_related(
        'application',
        'application__intake',
        'student',
    ).get(pk=invoice_id)
    application = invoice.application
    if (
        not application
        or application.status not in {'accepted', 'approved'}
        or invoice.balance_due > 0
    ):
        return None
    from apps.admissions.models import Enrollment

    intake = Intake.objects.select_for_update().get(pk=application.intake_id)
    enrollment = Enrollment.objects.filter(
        student=invoice.student,
        intake=intake,
    ).first()
    if enrollment and enrollment.status in {'enrolled', 'on_waitlist'}:
        return enrollment
    if intake.available_spots <= 0:
        status = 'on_waitlist'
    else:
        status = 'enrolled'
    enrollment = Enrollment(
        student=invoice.student,
        intake=intake,
        status=status,
    )
    enrollment.full_clean()
    enrollment.save()
    if status == 'on_waitlist':
        application.status = 'waitlisted'
        application.save(update_fields=('status', 'updated_at'))
    return enrollment


@transaction.atomic
def record_manual_payment(
    invoice_id,
    amount,
    method,
    actor,
    external_reference=None,
):
    amount = _money(amount)
    external_reference = (external_reference or '').strip() or None
    if amount <= 0:
        raise ValidationError('Payment amounts must be greater than zero.')
    if method not in dict(Payment.METHOD_CHOICES) or method in {'paynow', 'ecocash'}:
        raise ValidationError('Choose a valid manual payment method.')
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
    if invoice.status in {'draft', 'cancelled'}:
        raise ValidationError('Payments cannot be allocated to this invoice.')

    if external_reference:
        previous = Payment.objects.filter(
            external_reference=external_reference
        ).first()
        if previous:
            allocation = previous.allocations.filter(invoice=invoice).first()
            if (
                allocation
                and previous.amount == amount
                and previous.method == method
                and previous.status == 'confirmed'
            ):
                return previous
            raise ValidationError('This external payment reference is already in use.')
    if amount > invoice.balance_due:
        raise ValidationError('The payment exceeds the invoice balance due.')

    try:
        with transaction.atomic():
            payment = Payment.objects.create(
                method=method,
                status='confirmed',
                amount=amount,
                currency=invoice.currency,
                external_reference=external_reference,
                recorded_by=actor,
                confirmed_at=timezone.now(),
            )
    except IntegrityError:
        if not external_reference:
            raise
        previous = Payment.objects.select_for_update().filter(
            external_reference=external_reference
        ).first()
        if (
            previous
            and previous.allocations.filter(invoice=invoice).exists()
            and previous.amount == amount
            and previous.method == method
            and previous.status == 'confirmed'
        ):
            return previous
        raise ValidationError('This external payment reference is already in use.')
    PaymentAllocation.objects.create(
        payment=payment,
        invoice=invoice,
        amount=amount,
    )
    invoice.refresh_status()
    complete_application_enrollment(invoice.pk)
    _audit(
        actor,
        'payment_create',
        'Payment',
        payment.pk,
        'Manual payment recorded.',
        {
            'reference': payment.reference,
            'invoice_number': invoice.invoice_number,
            'amount': str(amount),
            'method': method,
        },
    )
    return payment


@transaction.atomic
def reverse_payment(payment_id, invoice_id, amount, reason, actor):
    amount = _money(amount)
    reason = reason.strip()
    if amount <= 0:
        raise ValidationError('Reversal amounts must be greater than zero.')
    if not reason:
        raise ValidationError('Provide a reason for the reversal.')
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    invoice = Invoice.objects.select_for_update().get(pk=invoice_id)
    if payment.status != 'confirmed':
        raise ValidationError('Only confirmed payments can be reversed.')
    allocation = PaymentAllocation.objects.filter(
        payment=payment,
        invoice=invoice,
    ).first()
    if not allocation:
        raise ValidationError('This payment is not allocated to the selected invoice.')
    reversed_amount = sum(
        (
            reversal.amount
            for reversal in PaymentReversal.objects.filter(
                payment=payment,
                invoice=invoice,
            )
        ),
        Decimal('0.00'),
    )
    if amount > allocation.amount - reversed_amount:
        raise ValidationError('The reversal exceeds the remaining allocated payment.')
    reversal = PaymentReversal.objects.create(
        payment=payment,
        invoice=invoice,
        amount=amount,
        reason=reason,
        created_by=actor,
    )
    invoice.refresh_status()
    _audit(
        actor,
        'payment_reverse',
        'PaymentReversal',
        reversal.pk,
        'Payment reversal recorded.',
        {
            'payment_reference': payment.reference,
            'invoice_number': invoice.invoice_number,
            'amount': str(amount),
            'reason': reason,
        },
    )
    return reversal
