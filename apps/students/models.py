from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum

from apps.core.models import TimeStampedModel


class CourseEnrollment(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending payment'
        ACTIVE = 'active', 'Active'
        SWITCHED = 'switched', 'Changed course'

    student = models.ForeignKey(
        'admissions.Student', on_delete=models.PROTECT, related_name='course_orders',
    )
    course = models.ForeignKey(
        'courses.Course', on_delete=models.PROTECT, related_name='course_orders',
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('student',),
                condition=models.Q(status='pending'),
                name='one_pending_course_per_student',
            ),
            models.UniqueConstraint(
                fields=('student', 'course'),
                condition=models.Q(status='active'),
                name='one_active_course_per_student',
            ),
            models.CheckConstraint(condition=models.Q(price__gte=0), name='course_order_price_nonnegative'),
        ]
        ordering = ('-created_at',)

    @property
    def amount_paid(self):
        return self.credit_entries.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    @property
    def balance(self):
        return max(Decimal('0.00'), self.price - self.amount_paid)

    def __str__(self):
        return f'{self.student} - {self.course}'


class DepositInvoice(TimeStampedModel):
    student = models.OneToOneField(
        'admissions.Student', on_delete=models.PROTECT, related_name='deposit_invoice',
    )
    invoice = models.OneToOneField(
        'finance.Invoice', on_delete=models.PROTECT, related_name='student_deposit',
    )


class CourseInvoice(TimeStampedModel):
    enrollment = models.ForeignKey(
        CourseEnrollment, on_delete=models.PROTECT, related_name='course_invoices',
    )
    invoice = models.OneToOneField(
        'finance.Invoice', on_delete=models.PROTECT, related_name='course_order_invoice',
    )


class CreditEntry(TimeStampedModel):
    student = models.ForeignKey(
        'admissions.Student', on_delete=models.PROTECT, related_name='credit_entries',
    )
    enrollment = models.ForeignKey(
        CourseEnrollment, on_delete=models.PROTECT, null=True, blank=True,
        related_name='credit_entries',
    )
    payment = models.OneToOneField(
        'finance.Payment', on_delete=models.PROTECT, null=True, blank=True,
        related_name='student_credit_entry',
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.CharField(max_length=200)

    class Meta:
        ordering = ('created_at', 'pk')
        constraints = [
            models.CheckConstraint(condition=~models.Q(amount=0), name='student_credit_nonzero'),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError('Credit entries are immutable.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Credit entries cannot be deleted.')
