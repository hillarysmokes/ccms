"""
Admissions models for student registration and applications.

Handles registration drafts, applications, admissions decisions, and enrollments.
"""

from decimal import Decimal
from uuid import uuid4

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.courses.models import Course, Intake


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
            random_part = str(uuid4().int)[:6]
            self.reference_number = f'APP{timestamp}{random_part}'
        super().save(*args, **kwargs)


class Student(TimeStampedModel):
    """
    Student profile created after admission approval.
    
    Stores permanent student information and history.
    """

    GENDER_CHOICES = (('M', _('Male')), ('F', _('Female')), ('O', _('Other')))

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

    def __str__(self):
        return f'{self.student_id} - {self.user.get_full_name()}'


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
