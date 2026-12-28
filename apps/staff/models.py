from uuid import uuid4

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class StaffProfile(TimeStampedModel):
    STATUS_CHOICES = (
        ('active', _('Active')),
        ('suspended', _('Suspended')),
        ('former', _('Former')),
    )

    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name='staff_profile',
    )
    staff_id = models.CharField(max_length=32, unique=True, blank=True)
    job_title = models.CharField(max_length=150)
    department = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True)
    hire_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='active')

    class Meta:
        ordering = ('user__last_name', 'user__first_name', 'user__username')

    def clean(self):
        super().clean()
        if self.user_id and not self.user.is_staff:
            raise ValidationError({'user': _('Staff profiles require a staff account.')})

    def save(self, *args, **kwargs):
        if not self.staff_id:
            self.staff_id = f'STAFF{timezone.localdate():%Y}{uuid4().hex[:8].upper()}'
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.staff_id} - {self.user.get_full_name() or self.user.username}'
