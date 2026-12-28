from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class FirstApplicationDeposit(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='first_application_deposit',
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('10.00'),
        editable=False,
    )
    currency = models.CharField(max_length=3, default='USD', editable=False)
    payment = models.OneToOneField(
        'finance.Payment',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='application_deposit',
    )
    application = models.OneToOneField(
        'admissions.Application',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='deposit_credit',
    )
    needs_review = models.BooleanField(default=False)

    class Meta:
        verbose_name = _('first application deposit charge')
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount=Decimal('10.00'), currency='USD'),
                name='first_application_deposit_usd_10',
            ),
        ]

    def __str__(self):
        return f'{self.user} - {self.currency} {self.amount}'


class PaynowAttempt(TimeStampedModel):
    class State(models.TextChoices):
        STARTING = 'starting', _('Starting')
        PENDING = 'pending', _('Pending')
        UNKNOWN = 'unknown', _('Requires reconciliation')
        PAID = 'paid', _('Paid')
        CANCELLED = 'cancelled', _('Cancelled')
        REVIEW = 'review', _('Requires reconciliation')

    deposit = models.ForeignKey(
        FirstApplicationDeposit,
        on_delete=models.PROTECT,
        related_name='paynow_attempts',
    )
    reference = models.UUIDField(default=uuid4, unique=True, editable=False)
    state = models.CharField(max_length=12, choices=State.choices, default=State.STARTING)
    poll_url = models.URLField(max_length=1000, blank=True)
    checkout_url = models.URLField(max_length=1000, blank=True)
    paynow_reference = models.CharField(max_length=100, blank=True)
    payment = models.OneToOneField(
        'finance.Payment',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='paynow_attempt',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('deposit',),
                condition=models.Q(state__in=('starting', 'pending', 'unknown', 'review')),
                name='one_unresolved_paynow_attempt',
            ),
        ]


class InvoicePaymentAttempt(TimeStampedModel):
    class Provider(models.TextChoices):
        PAYNOW = 'paynow', _('Paynow')
        ECOCASH = 'ecocash', _('EcoCash')

    class Status(models.TextChoices):
        STARTING = 'starting', _('Starting')
        PENDING = 'pending', _('Pending')
        UNKNOWN = 'unknown', _('Requires reconciliation')
        PAID = 'paid', _('Paid')
        FAILED = 'failed', _('Failed')
        REVIEW = 'review', _('Requires reconciliation')

    invoice = models.ForeignKey(
        'finance.Invoice',
        on_delete=models.PROTECT,
        related_name='online_payment_attempts',
    )
    student = models.ForeignKey(
        'admissions.Student',
        on_delete=models.PROTECT,
        related_name='online_payment_attempts',
    )
    reference = models.UUIDField(default=uuid4, unique=True, editable=False)
    provider = models.CharField(max_length=10, choices=Provider.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3)
    customer_ecocash_number = models.CharField(max_length=12, blank=True)
    client_correlator = models.CharField(max_length=80, unique=True)
    reference_code = models.CharField(max_length=80, unique=True)
    provider_reference = models.CharField(max_length=100, null=True, blank=True, unique=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.STARTING)
    api_response = models.JSONField(default=dict, blank=True)
    checkout_url = models.URLField(max_length=1000, blank=True)
    poll_url = models.URLField(max_length=1000, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    late_success = models.BooleanField(default=False)
    payment = models.OneToOneField(
        'finance.Payment',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='online_payment_attempt',
    )

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=('provider', 'status', 'created_at')),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=('invoice',),
                condition=models.Q(status__in=('starting', 'pending', 'unknown', 'review')),
                name='one_active_invoice_payment',
            ),
        ]

    def __str__(self):
        return f'{self.get_provider_display()} {self.reference_code}'
