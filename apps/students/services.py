from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.admissions.models import Application, Student
from apps.courses.models import Course
from apps.finance.models import Invoice, InvoiceLine
from apps.finance.services import issue_invoice
from apps.payments.models import FirstApplicationDeposit, InvoicePaymentAttempt

from .models import CourseEnrollment, CourseInvoice, CreditEntry, DepositInvoice


UNRESOLVED = (
    InvoicePaymentAttempt.Status.STARTING,
    InvoicePaymentAttempt.Status.PENDING,
    InvoicePaymentAttempt.Status.UNKNOWN,
    InvoicePaymentAttempt.Status.REVIEW,
)


def available_credit(student):
    return student.credit_entries.filter(enrollment__isnull=True).aggregate(
        total=Sum('amount'),
    )['total'] or Decimal('0.00')


@transaction.atomic
def ensure_student(user):
    get_user_model().objects.select_for_update().get(pk=user.pk)
    student = Student.objects.filter(user=user).first()
    if student:
        return student
    return Student.objects.create(
        user=user,
        student_id=f'CC{timezone.now():%Y%m%d}{uuid4().hex[:12].upper()}',
        phone='',
    )


def _new_invoice(student, description, amount):
    invoice = Invoice.objects.create(
        student=student,
        description=description,
        due_date=timezone.localdate() + timedelta(days=30),
        created_by=student.user,
    )
    InvoiceLine.objects.create(invoice=invoice, description=description, unit_price=amount)
    return issue_invoice(invoice.pk, student.user)


def _move_credit(student, enrollment, amount, to_course):
    if amount <= 0:
        return
    direction = Decimal('1') if to_course else Decimal('-1')
    CreditEntry.objects.create(
        student=student, amount=-direction * amount,
        description=f'Credit transfer: {enrollment.course.name}',
    )
    CreditEntry.objects.create(
        student=student, enrollment=enrollment, amount=direction * amount,
        description=f'Credit transfer: {enrollment.course.name}',
    )


def _apply_available_credit(student, enrollment):
    amount = min(available_credit(student), enrollment.balance)
    _move_credit(student, enrollment, amount, to_course=True)
    if enrollment.balance == 0:
        enrollment.status = CourseEnrollment.Status.ACTIVE
        enrollment.save(update_fields=('status', 'updated_at'))


@transaction.atomic
def select_course(user, course_id):
    student = ensure_student(user)
    student = Student.objects.select_for_update().get(pk=student.pk)
    if not student.active or student.status != 'active':
        raise ValidationError('Your student account is not active. Contact the college.')
    course = Course.objects.filter(pk=course_id, published=True).first()
    if not course:
        raise ValidationError('This course is not available.')
    if course.fee < 0:
        raise ValidationError('This course has an invalid price.')
    if student.course_orders.filter(course=course, status=CourseEnrollment.Status.ACTIVE).exists():
        raise ValidationError('You are already enrolled in this course.')

    deposit = DepositInvoice.objects.filter(student=student).select_related('invoice').first()
    if not deposit and (
        FirstApplicationDeposit.objects.filter(user=user).exists()
        or Application.objects.filter(user=user).exists()
    ):
        raise ValidationError(
            'Your existing account requires a financial review before selecting a course. '
            'Contact the college; existing payments will be preserved.'
        )
    current = student.course_orders.filter(status=CourseEnrollment.Status.PENDING).first()
    if current and current.course_id == course.pk:
        return current
    pending_invoices = Invoice.objects.filter(student=student).filter(
        models_for_pending_orders(student)
    )
    if InvoicePaymentAttempt.objects.filter(
        invoice__in=pending_invoices, status__in=UNRESOLVED,
    ).exists():
        raise ValidationError('Resolve your pending payment before changing courses.')
    if current:
        _move_credit(student, current, current.amount_paid, to_course=False)
        current.status = CourseEnrollment.Status.SWITCHED
        current.save(update_fields=('status', 'updated_at'))
        for invoice in Invoice.objects.filter(
            course_order_invoice__enrollment=current,
        ).exclude(status__in=('paid', 'cancelled')):
            invoice.status = 'cancelled'
            invoice.save(update_fields=('status', 'updated_at'))

    enrollment = CourseEnrollment.objects.create(
        student=student, course=course, price=course.fee,
    )
    if not deposit:
        invoice = _new_invoice(student, 'First course deposit', Decimal('10.00'))
        deposit = DepositInvoice.objects.create(student=student, invoice=invoice)
    if deposit.invoice.status == 'paid':
        _apply_available_credit(student, enrollment)
    return enrollment


def models_for_pending_orders(student):
    from django.db.models import Q

    return Q(student_deposit__student=student) | Q(
        course_order_invoice__enrollment__student=student,
        course_order_invoice__enrollment__status=CourseEnrollment.Status.PENDING,
    )


@transaction.atomic
def course_balance_invoice(user, enrollment_id):
    student = ensure_student(user)
    student = Student.objects.select_for_update().get(pk=student.pk)
    enrollment = CourseEnrollment.objects.select_related('course').get(
        pk=enrollment_id, student=student,
    )
    if not student.active or student.status != 'active':
        raise ValidationError('Your student account is not active.')
    if enrollment.status != CourseEnrollment.Status.PENDING:
        raise ValidationError('This course has no outstanding balance.')
    deposit = DepositInvoice.objects.select_related('invoice').get(student=student)
    if deposit.invoice.status != 'paid':
        raise ValidationError('Pay and verify the first course deposit first.')
    _apply_available_credit(student, enrollment)
    if enrollment.status == CourseEnrollment.Status.ACTIVE:
        return None
    existing = CourseInvoice.objects.filter(
        enrollment=enrollment,
        invoice__status__in=('unpaid', 'partially_paid', 'overdue'),
    ).select_related('invoice').first()
    if existing:
        if existing.invoice.balance_due != enrollment.balance:
            raise ValidationError('This course payment requires financial review.')
        return existing.invoice
    invoice = _new_invoice(student, f'{enrollment.course.name} course balance', enrollment.balance)
    CourseInvoice.objects.create(enrollment=enrollment, invoice=invoice)
    return invoice


def credit_invoice_payment(invoice, payment):
    """Run inside settlement's transaction while holding the student lock."""
    deposit = DepositInvoice.objects.filter(invoice=invoice).first()
    course_invoice = CourseInvoice.objects.select_related('enrollment').filter(invoice=invoice).first()
    if not deposit and not course_invoice:
        return
    student = Student.objects.select_for_update().get(pk=invoice.student_id)
    if CreditEntry.objects.filter(payment=payment).exists():
        return
    if deposit and deposit.student_id != student.pk:
        raise ValidationError('Deposit ownership does not match the invoice.')
    if course_invoice and (
        course_invoice.enrollment.student_id != student.pk
        or course_invoice.enrollment.status != CourseEnrollment.Status.PENDING
        or course_invoice.enrollment.balance != payment.amount
    ):
        raise ValidationError('Course payment requires reconciliation.')
    CreditEntry.objects.create(
        student=student, payment=payment, amount=payment.amount,
        description=f'Verified payment {payment.reference}',
    )
    enrollment = student.course_orders.filter(status=CourseEnrollment.Status.PENDING).first()
    if enrollment:
        _apply_available_credit(student, enrollment)
