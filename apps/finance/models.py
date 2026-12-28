from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.admissions.models import Student


class Invoice(TimeStampedModel):
    STATUS_CHOICES = (
        ('draft', _('Draft')),
        ('unpaid', _('Unpaid')),
        ('partially_paid', _('Partially Paid')),
        ('paid', _('Paid')),
        ('overdue', _('Overdue')),
        ('cancelled', _('Cancelled')),
    )

    student = models.ForeignKey(
        Student,
        on_delete=models.PROTECT,
        related_name='invoices',
    )
    application = models.OneToOneField(
        'admissions.Application',
        on_delete=models.PROTECT,
        related_name='invoice',
        null=True,
        blank=True,
    )
    invoice_number = models.CharField(max_length=40, unique=True, blank=True)
    description = models.CharField(max_length=255, blank=True)
    currency = models.CharField(max_length=3, default='USD')
    due_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    issued_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        'auth.User',
        on_delete=models.PROTECT,
        related_name='invoices_created',
    )

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'due_date']),
            models.Index(fields=['student', 'status']),
        ]

    def __str__(self):
        return self.invoice_number or f'Draft invoice {self.pk}'

    def save(self, *args, **kwargs):
        if self.pk:
            original = Invoice.objects.filter(pk=self.pk).values(
                'student_id',
                'application_id',
                'currency',
                'due_date',
                'description',
            ).first()
            if original and any(
                original[field] != getattr(self, field)
                for field in (
                    'student_id',
                    'application_id',
                    'currency',
                    'due_date',
                    'description',
                )
            ) and Invoice.objects.filter(pk=self.pk).exclude(status='draft').exists():
                raise ValidationError(_('Issued invoices cannot be edited.'))
        if not self.invoice_number:
            self.invoice_number = f'INV{timezone.now():%Y%m%d}{uuid4().hex[:10].upper()}'
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status != 'draft':
            raise ValidationError(_('Issued invoices cannot be deleted.'))
        return super().delete(*args, **kwargs)

    @property
    def total_amount(self):
        return sum((line.total_amount for line in self.lines.all()), Decimal('0.00'))

    @property
    def paid_amount(self):
        allocations = self.allocations.filter(payment__status='confirmed')
        allocated = sum((allocation.amount for allocation in allocations), Decimal('0.00'))
        reversed_amount = sum(
            (reversal.amount for reversal in self.payment_reversals.all()),
            Decimal('0.00'),
        )
        return allocated - reversed_amount

    @property
    def balance_due(self):
        return max(Decimal('0.00'), self.total_amount - self.paid_amount)

    def refresh_status(self):
        if self.status in {'draft', 'cancelled'}:
            return self.status
        total = self.total_amount
        paid = self.paid_amount
        if total > 0 and paid >= total:
            self.status = 'paid'
        elif paid > 0:
            self.status = 'partially_paid'
        elif self.due_date < timezone.localdate():
            self.status = 'overdue'
        else:
            self.status = 'unpaid'
        self.save(update_fields=('status', 'updated_at'))
        return self.status


class InvoiceLine(TimeStampedModel):
    LINE_TYPES = (
        ('charge', _('Charge')),
        ('discount', _('Discount or scholarship')),
    )

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='lines')
    description = models.CharField(max_length=255)
    line_type = models.CharField(max_length=12, choices=LINE_TYPES, default='charge')
    quantity = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal('1.00'),
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return self.description

    @property
    def total_amount(self):
        total = (self.quantity * self.unit_price).quantize(Decimal('0.01'))
        return -total if self.line_type == 'discount' else total

    def clean(self):
        super().clean()
        if self.invoice_id:
            invoice = self.invoice
            if invoice.status != 'draft':
                raise ValidationError(_('Issued invoice lines cannot be changed.'))

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.invoice_id:
            invoice = Invoice.objects.select_for_update().get(pk=self.invoice_id)
            if invoice.status != 'draft':
                raise ValidationError(_('Issued invoice lines cannot be changed.'))
        super().save(*args, **kwargs)

    @transaction.atomic
    def delete(self, *args, **kwargs):
        invoice = Invoice.objects.select_for_update().get(pk=self.invoice_id)
        if invoice.status != 'draft':
            raise ValidationError(_('Issued invoice lines cannot be deleted.'))
        return super().delete(*args, **kwargs)


class Payment(TimeStampedModel):
    METHOD_CHOICES = (
        ('paynow', _('Paynow')),
        ('ecocash', _('EcoCash')),
        ('bank_transfer', _('Bank Transfer')),
        ('cash', _('Cash')),
        ('mobile_money', _('Mobile Money')),
        ('other', _('Other')),
    )
    STATUS_CHOICES = (
        ('pending', _('Pending')),
        ('confirmed', _('Confirmed')),
        ('failed', _('Failed')),
    )

    reference = models.CharField(max_length=40, unique=True, blank=True)
    external_reference = models.CharField(
        max_length=120,
        unique=True,
        null=True,
        blank=True,
    )
    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='pending')
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    currency = models.CharField(max_length=3, default='USD')
    recorded_by = models.ForeignKey(
        'auth.User',
        on_delete=models.PROTECT,
        related_name='payments_recorded',
        null=True,
        blank=True,
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['status', 'created_at'])]

    def __str__(self):
        return self.reference

    def save(self, *args, **kwargs):
        if self.pk and Payment.objects.filter(pk=self.pk, status='confirmed').exists():
            raise ValidationError(_('Confirmed payments are immutable. Record a reversal instead.'))
        if not self.reference:
            self.reference = f'PAY{timezone.now():%Y%m%d}{uuid4().hex[:10].upper()}'
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(_('Payments cannot be deleted.'))


class PaymentAllocation(TimeStampedModel):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name='allocations')
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='allocations')
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('payment', 'invoice'),
                name='unique_payment_invoice_allocation',
            )
        ]

    def clean(self):
        super().clean()
        if self.payment_id:
            payment = self.payment
            allocated = PaymentAllocation.objects.filter(
                payment_id=self.payment_id,
            ).exclude(pk=self.pk).aggregate(total=models.Sum('amount'))['total'] or Decimal('0.00')
            if allocated + self.amount > payment.amount:
                raise ValidationError(_('Allocations cannot exceed their payment amount.'))
            if self.invoice.currency != payment.currency:
                raise ValidationError(_('Payment and invoice currencies must match.'))
        if self.invoice_id and self.invoice.status in {'draft', 'cancelled'}:
            raise ValidationError(_('Payments cannot be allocated to this invoice.'))

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(_('Payment allocations are immutable.'))
        Payment.objects.select_for_update().get(pk=self.payment_id)
        Invoice.objects.select_for_update().get(pk=self.invoice_id)
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.payment.status == 'confirmed':
            raise ValidationError(_('Confirmed payment allocations cannot be deleted.'))
        return super().delete(*args, **kwargs)


class PaymentReversal(TimeStampedModel):
    payment = models.ForeignKey(
        Payment,
        on_delete=models.PROTECT,
        related_name='reversals',
    )
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.PROTECT,
        related_name='payment_reversals',
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    reason = models.TextField()
    created_by = models.ForeignKey(
        'auth.User',
        on_delete=models.PROTECT,
        related_name='payment_reversals_created',
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Reversal {self.pk} for {self.payment.reference}'

    def clean(self):
        super().clean()
        if not self.payment_id or not self.invoice_id:
            return
        if self.payment.status != 'confirmed':
            raise ValidationError(_('Only confirmed payments can be reversed.'))
        allocation = PaymentAllocation.objects.filter(
            payment_id=self.payment_id,
            invoice_id=self.invoice_id,
        ).first()
        if not allocation:
            raise ValidationError(_('The payment is not allocated to this invoice.'))
        reversed_amount = PaymentReversal.objects.filter(
            payment_id=self.payment_id,
            invoice_id=self.invoice_id,
        ).exclude(pk=self.pk).aggregate(total=models.Sum('amount'))['total'] or Decimal('0.00')
        if self.amount + reversed_amount > allocation.amount:
            raise ValidationError(_('Reversals cannot exceed the allocated payment amount.'))
        if self.payment.currency != self.invoice.currency:
            raise ValidationError(_('Payment and invoice currencies must match.'))
        if not self.reason.strip():
            raise ValidationError(_('Provide a reason for the reversal.'))

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(_('Payment reversals are immutable.'))
        Payment.objects.select_for_update().get(pk=self.payment_id)
        Invoice.objects.select_for_update().get(pk=self.invoice_id)
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(_('Payment reversals cannot be deleted.'))
