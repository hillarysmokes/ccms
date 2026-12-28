"""
Admissions models for student registration and applications.

Handles registration drafts, applications, admissions decisions, and enrollments.
"""

from uuid import uuid4

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.validators import validate_document_upload, validate_image_upload
from apps.courses.models import Course, Intake
from apps.documents.storage import private_document_storage


class RegistrationDraft(TimeStampedModel):
    """
    Incomplete student registration draft.
    
    Allows students to save progress and return later.
    """

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='registration_draft',
        null=True,
        blank=True,
    )
    # Personal Information
    full_name = models.CharField(
        _('full name'),
        max_length=255,
    )
    email = models.EmailField(
        _('email'),
    )
    phone = models.CharField(
        _('phone number'),
        max_length=20,
        blank=True,
    )
    whatsapp = models.CharField(
        _('WhatsApp number'),
        max_length=20,
        blank=True,
    )
    date_of_birth = models.DateField(
        _('date of birth'),
        null=True,
        blank=True,
    )
    gender = models.CharField(
        _('gender'),
        max_length=10,
        choices=(('M', _('Male')), ('F', _('Female')), ('O', _('Other'))),
        blank=True,
    )
    residential_area = models.CharField(
        _('residential area'),
        max_length=255,
        blank=True,
    )
    address = models.TextField(_('address'), blank=True)
    education_level = models.CharField(_('highest education level'), max_length=150, blank=True)
    emergency_contact_name = models.CharField(_('emergency contact name'), max_length=255, blank=True)
    emergency_contact_phone = models.CharField(_('emergency contact phone'), max_length=20, blank=True)
    # Application Info
    previous_experience = models.TextField(
        _('previous computer experience'),
        blank=True,
    )
    enrollment_reason = models.TextField(
        _('reason for enrolling'),
        blank=True,
    )
    selected_course = models.ForeignKey(
        Course,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='registration_drafts',
    )
    selected_intake = models.ForeignKey(
        Intake,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='registration_drafts',
    )
    completed = models.BooleanField(
        _('completed'),
        default=False,
    )

    class Meta:
        verbose_name = _('Registration Draft')
        verbose_name_plural = _('Registration Drafts')
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.full_name} - {"Complete" if self.completed else "Draft"}'


class Application(TimeStampedModel):
    """
    Student application for a course intake.
    
    Linked to registration draft and handles admission workflow.
    """

    STATUS_CHOICES = (
        ('submitted', _('Submitted')),
        ('under_review', _('Under Review')),
        ('awaiting_documents', _('Awaiting Documents')),
        ('accepted', _('Accepted')),
        ('waitlisted', _('Waitlisted')),
        ('approved', _('Approved')),
        ('rejected', _('Rejected')),
        ('withdrawn', _('Withdrawn')),
    )

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='applications',
    )
    reference_number = models.CharField(
        _('application reference'),
        max_length=50,
        unique=True,
        editable=False,
    )
    registration_draft = models.ForeignKey(
        RegistrationDraft,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='applications',
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='applications',
    )
    intake = models.ForeignKey(
        Intake,
        on_delete=models.CASCADE,
        related_name='applications',
    )
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=STATUS_CHOICES,
        default='submitted',
    )
    submitted_date = models.DateTimeField(
        _('submitted date'),
        auto_now_add=True,
    )
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_applications',
    )
    reviewed_date = models.DateTimeField(
        _('reviewed date'),
        null=True,
        blank=True,
    )
    reviewer_notes = models.TextField(
        _('reviewer notes'),
        blank=True,
    )
    rejection_reason = models.TextField(
        _('rejection reason'),
        blank=True,
    )
    applicant_name = models.CharField(_('applicant name'), max_length=255, blank=True)
    applicant_email = models.EmailField(_('applicant email'), blank=True)
    applicant_phone = models.CharField(_('applicant phone'), max_length=20, blank=True)
    residential_area = models.CharField(_('residential area'), max_length=255, blank=True)
    address = models.TextField(_('address'), blank=True)
    education_level = models.CharField(_('highest education level'), max_length=150, blank=True)
    previous_experience = models.TextField(_('previous computer experience'), blank=True)
    enrollment_reason = models.TextField(_('reason for enrolling'), blank=True)
    emergency_contact_name = models.CharField(_('emergency contact name'), max_length=255, blank=True)
    emergency_contact_phone = models.CharField(_('emergency contact phone'), max_length=20, blank=True)

    class Meta:
        verbose_name = _('Application')
        verbose_name_plural = _('Applications')
        ordering = ['-submitted_date']
        unique_together = ('user', 'intake')
        indexes = [
            models.Index(fields=['status', 'submitted_date']),
            models.Index(fields=['user', 'status']),
        ]

    def __str__(self):
        return f'{self.reference_number} - {self.user.get_full_name()}'

    def save(self, *args, **kwargs):
        if not self.reference_number:
            timestamp = timezone.now().strftime('%Y%m%d')
            random_part = uuid4().hex[:12].upper()
            self.reference_number = f'APP{timestamp}{random_part}'
        super().save(*args, **kwargs)


class ApplicationDocument(TimeStampedModel):
    DOCUMENT_TYPES = (
        ('identity', _('Identity document')),
        ('education', _('Education record')),
        ('other', _('Other supporting document')),
    )

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name='documents',
    )
    document_type = models.CharField(
        _('document type'),
        max_length=20,
        choices=DOCUMENT_TYPES,
        default='other',
    )
    file = models.FileField(
        _('document'),
        upload_to='applications/',
        storage=private_document_storage,
        validators=[
            FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png']),
            validate_document_upload,
        ],
    )
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='application_documents_uploaded',
    )

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.application.reference_number} - {self.get_document_type_display()}'


class Student(TimeStampedModel):
    """
    Student profile created after admission approval.
    
    Stores permanent student information and history.
    """

    GENDER_CHOICES = (('M', _('Male')), ('F', _('Female')), ('O', _('Other')))
    STATUS_CHOICES = (
        ('active', _('Active')),
        ('pending', _('Pending')),
        ('suspended', _('Suspended')),
        ('graduated', _('Graduated')),
        ('withdrawn', _('Withdrawn')),
        ('deferred', _('Deferred')),
    )

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
    )
    student_id = models.CharField(
        _('student ID'),
        max_length=50,
        unique=True,
    )
    date_of_birth = models.DateField(
        _('date of birth'),
        null=True,
        blank=True,
    )
    gender = models.CharField(
        _('gender'),
        max_length=10,
        choices=GENDER_CHOICES,
        blank=True,
    )
    phone = models.CharField(
        _('phone number'),
        max_length=20,
    )
    whatsapp = models.CharField(
        _('WhatsApp number'),
        max_length=20,
        blank=True,
    )
    residential_area = models.CharField(
        _('residential area'),
        max_length=255,
        blank=True,
    )
    address = models.TextField(_('address'), blank=True)
    emergency_contact_name = models.CharField(_('emergency contact name'), max_length=255, blank=True)
    emergency_contact_phone = models.CharField(_('emergency contact phone'), max_length=20, blank=True)
    photograph = models.ImageField(
        _('photograph'),
        upload_to='students/',
        blank=True,
        storage=private_document_storage,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png']),
            validate_image_upload,
        ],
    )
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=STATUS_CHOICES,
        default='active',
    )
    admission_application = models.OneToOneField(
        Application,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='student_record',
    )
    enrollment_date = models.DateField(
        _('enrollment date'),
        auto_now_add=True,
    )
    active = models.BooleanField(
        _('active'),
        default=True,
    )

    class Meta:
        verbose_name = _('Student')
        verbose_name_plural = _('Students')
        ordering = ['-enrollment_date']

    def clean(self):
        super().clean()
        if self.status == 'active' and not self.active:
            self.active = True

    def __str__(self):
        return f'{self.student_id} - {self.user.get_full_name()}'

    def save(self, *args, **kwargs):
        self.active = self.status == 'active'
        super().save(*args, **kwargs)


class Enrollment(TimeStampedModel):
    """
    Student enrollment in an intake.
    
    Tracks which students are taking which courses.
    """

    STATUS_CHOICES = (
        ('enrolled', _('Enrolled')),
        ('on_waitlist', _('Waiting List')),
        ('withdrawn', _('Withdrawn')),
        ('completed', _('Completed')),
    )

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='enrollments',
    )
    intake = models.ForeignKey(
        Intake,
        on_delete=models.CASCADE,
        related_name='enrollments',
    )
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=STATUS_CHOICES,
        default='enrolled',
    )
    enrollment_date = models.DateTimeField(
        _('enrollment date'),
        auto_now_add=True,
    )
    completion_date = models.DateField(
        _('completion date'),
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _('Enrollment')
        verbose_name_plural = _('Enrollments')
        ordering = ['intake', 'student']
        unique_together = ('student', 'intake')
        indexes = [
            models.Index(fields=['intake', 'status']),
            models.Index(fields=['student', 'status']),
        ]

    def clean(self):
        super().clean()
        if (
            self.status == 'enrolled'
            and self.intake_id
            and self.intake.available_spots <= 0
            and not (
                self.pk
                and Enrollment.objects.filter(
                    pk=self.pk,
                    status='enrolled',
                ).exists()
            )
        ):
            raise ValidationError(_('This intake has reached its capacity.'))

    def __str__(self):
        return f'{self.student.student_id} - {self.intake.code}'


class WaitingList(TimeStampedModel):
    """
    Waiting list when intake reaches capacity.
    
    Students are promoted to enrolled when space becomes available.
    """

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='waiting_lists',
    )
    intake = models.ForeignKey(
        Intake,
        on_delete=models.CASCADE,
        related_name='waiting_list_entries',
    )
    position = models.PositiveIntegerField(
        _('position in queue'),
        help_text=_('Lower number = higher priority'),
    )
    priority_date = models.DateTimeField(
        _('priority date'),
        auto_now_add=True,
    )
    promoted = models.BooleanField(
        _('promoted'),
        default=False,
    )
    promotion_date = models.DateTimeField(
        _('promotion date'),
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _('Waiting List Entry')
        verbose_name_plural = _('Waiting List Entries')
        ordering = ['intake', 'position']
        unique_together = ('student', 'intake')

    def __str__(self):
        return f'{self.student.student_id} - Waiting (Pos: {self.position})'
