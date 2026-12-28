"""
Core models for CCMS 2.0.

Provides base classes and shared models used across the system.
"""

from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.validators import validate_image_upload


class TimeStampedModel(models.Model):
    """
    Abstract base model that provides self-updating created_at and updated_at fields.
    
    All models should inherit from this to maintain consistent timestamps.
    """
    
    created_at = models.DateTimeField(
        _('created at'),
        auto_now_add=True,
        editable=False,
    )
    updated_at = models.DateTimeField(
        _('updated at'),
        auto_now=True,
    )

    class Meta:
        abstract = True
        ordering = ['-created_at']


class GenericStatusModel(TimeStampedModel):
    """
    Abstract base model that provides a status field.
    
    Subclasses should define their own STATUS_CHOICES tuple.
    """
    
    STATUS_CHOICES = []
    
    status = models.CharField(
        _('status'),
        max_length=50,
        choices=STATUS_CHOICES,
    )

    class Meta:
        abstract = True


class Settings(TimeStampedModel):
    """
    Global system settings that can be configured through the admin interface.
    
    Stores college configuration, Paynow settings, and other system-wide parameters.
    Uses a singleton pattern - only one instance should exist.
    """
    
    # College Information
    college_name = models.CharField(
        _('college name'),
        max_length=255,
        default='Clyix Computer College',
    )
    college_email = models.EmailField(
        _('college email'),
        default='info@clyix.co.zw',
    )
    college_phone = models.CharField(
        _('college phone'),
        max_length=20,
        blank=True,
    )
    college_location = models.TextField(
        _('college location'),
        blank=True,
    )
    college_logo = models.ImageField(
        _('college logo'),
        upload_to='college/',
        null=True,
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_image_upload,
        ],
    )
    college_banner = models.ImageField(
        _('college homepage banner'),
        upload_to='college/',
        null=True,
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_image_upload,
        ],
    )

    # Paynow Configuration
    paynow_integration_id = models.CharField(
        _('Paynow integration ID'),
        max_length=255,
        blank=True,
        help_text=_('Merchant integration ID from Paynow'),
    )
    paynow_return_url = models.URLField(
        _('Paynow return URL'),
        blank=True,
        help_text=_('URL where customers return after payment'),
    )
    paynow_result_url = models.URLField(
        _('Paynow result URL'),
        blank=True,
        help_text=_('Server URL where Paynow sends payment results'),
    )
    paynow_currency = models.CharField(
        _('Paynow currency'),
        max_length=3,
        default='USD',
        help_text=_('Currency code for Paynow transactions'),
    )
    paynow_deposit_enabled = models.BooleanField(
        _('enable first-course deposit'),
        default=False,
        help_text=_('Allow students to pay first-course deposit'),
    )

    # Website Settings
    website_title = models.CharField(
        _('website title'),
        max_length=255,
        default='Clyix Computer College',
    )
    website_tagline = models.CharField(
        _('website tagline'),
        max_length=255,
        blank=True,
    )
    website_meta_description = models.TextField(
        _('website meta description'),
        blank=True,
    )

    # Feature Flags
    registration_enabled = models.BooleanField(
        _('enable student registration'),
        default=True,
    )
    applications_enabled = models.BooleanField(
        _('enable applications'),
        default=True,
    )

    class Meta:
        verbose_name = _('Settings')
        verbose_name_plural = _('Settings')

    def __str__(self):
        return _('College Settings')

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def objects_safe(cls):
        """Get or create the singleton settings instance."""
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class AuditLog(TimeStampedModel):
    """
    Immutable audit trail for tracking important system actions.
    
    Records all significant changes for compliance and security.
    """
    
    ACTION_CHOICES = (
        ('login', _('Login')),
        ('logout', _('Logout')),
        ('login_failed', _('Failed Login')),
        ('user_create', _('User Created')),
        ('user_update', _('User Updated')),
        ('user_delete', _('User Deleted')),
        ('account_activation', _('Account Activated')),
        ('account_deactivation', _('Account Deactivated')),
        ('course_create', _('Course Created')),
        ('course_update', _('Course Updated')),
        ('course_publish', _('Course Published')),
        ('course_unpublish', _('Course Unpublished')),
        ('intake_create', _('Intake Created')),
        ('intake_update', _('Intake Updated')),
        ('intake_status_change', _('Intake Status Changed')),
        ('application_submit', _('Application Submitted')),
        ('application_approve', _('Application Approved')),
        ('application_reject', _('Application Rejected')),
        ('student_enroll', _('Student Enrolled')),
        ('staff_profile_create', _('Staff Profile Created')),
        ('staff_profile_update', _('Staff Profile Updated')),
        ('assessment_create', _('Assessment Created')),
        ('attendance_create', _('Attendance Recorded')),
        ('attendance_update', _('Attendance Updated')),
        ('grade_create', _('Grade Recorded')),
        ('grade_update', _('Grade Updated')),
        ('notification_send', _('Notification Sent')),
        ('application_update', _('Application Reviewed')),
        ('payment_create', _('Payment Created')),
        ('payment_verify', _('Payment Verified')),
        ('payment_correct', _('Payment Corrected')),
        ('payment_reverse', _('Payment Reversed')),
        ('invoice_generate', _('Invoice Generated')),
        ('invoice_update', _('Invoice Updated')),
        ('certificate_issue', _('Certificate Issued')),
        ('certificate_revoke', _('Certificate Revoked')),
        ('settings_update', _('Settings Updated')),
    )

    # Who performed the action
    user = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs_created',
    )
    
    # What happened
    action = models.CharField(
        _('action'),
        max_length=50,
        choices=ACTION_CHOICES,
    )
    
    # What entity was affected
    entity_type = models.CharField(
        _('entity type'),
        max_length=100,
        help_text=_('Model name or entity type affected'),
    )
    entity_id = models.CharField(
        _('entity ID'),
        max_length=100,
    )
    
    # Details of what changed
    description = models.TextField(
        _('description'),
        blank=True,
    )
    details = models.JSONField(
        _('details'),
        default=dict,
        blank=True,
        help_text=_('JSON data with detailed changes'),
    )

    # Context
    ip_address = models.GenericIPAddressField(
        _('IP address'),
        null=True,
        blank=True,
    )
    user_agent = models.TextField(
        _('user agent'),
        blank=True,
    )

    class Meta:
        verbose_name = _('Audit Log')
        verbose_name_plural = _('Audit Logs')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['action', '-created_at']),
            models.Index(fields=['entity_type', 'entity_id']),
        ]

    def __str__(self):
        return f'{self.action} - {self.entity_type}#{self.entity_id}'

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(_('Audit records are immutable.'))
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(_('Audit records cannot be deleted.'))
