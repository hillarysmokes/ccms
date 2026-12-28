from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class Notification(TimeStampedModel):
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='ccms_notifications',
    )
    title = models.CharField(max_length=180)
    body = models.TextField()
    link = models.CharField(max_length=255, blank=True)
    sent_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='notifications_sent',
    )
    email_sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=('recipient', 'read_at', '-created_at')),
        ]

    def clean(self):
        super().clean()
        if self.link and (
            not self.link.startswith('/')
            or self.link.startswith('//')
            or '\\' in self.link
        ):
            raise ValidationError({
                'link': _('Notification links must be paths within this website.')
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.title} -> {self.recipient}'
