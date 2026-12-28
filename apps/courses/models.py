"""
Course management models.

Courses are the main offerings of the college with intakes for enrollment.
"""

from decimal import Decimal

from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.utils import unique_slug
from apps.core.validators import validate_image_upload
from apps.website.models import CourseCategory


class Instructor(TimeStampedModel):
    """
    Instructor/trainer information.
    """

    first_name = models.CharField(
        _('first name'),
        max_length=100,
    )
    last_name = models.CharField(
        _('last name'),
        max_length=100,
    )
    email = models.EmailField(
        _('email'),
        blank=True,
    )
    phone = models.CharField(
        _('phone'),
        max_length=20,
        blank=True,
    )
    bio = models.TextField(
        _('biography'),
        blank=True,
    )
    avatar = models.ImageField(
        _('profile image'),
        upload_to='instructors/',
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_image_upload,
        ],
    )
    active = models.BooleanField(
        _('active'),
        default=True,
    )

    class Meta:
        verbose_name = _('Instructor')
        verbose_name_plural = _('Instructors')
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return f'{self.first_name} {self.last_name}'

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'


class Course(TimeStampedModel):
    """
    College course offering.
    
    Contains course information, pricing, and requirements.
    """

    TRAINING_MODE_CHOICES = (
        ('physical', _('Physical/In-Person')),
        ('online', _('Online')),
        ('hybrid', _('Hybrid (Online + Physical)')),
    )

    name = models.CharField(
        _('course name'),
        max_length=255,
    )
    slug = models.SlugField(
        _('URL slug'),
        unique=True,
        blank=True,
        help_text=_('Auto-generated from name if left blank'),
    )
    category = models.ForeignKey(
        CourseCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='courses',
    )
    short_description = models.CharField(
        _('short description'),
        max_length=500,
        help_text=_('Displayed in course listings'),
    )
    description = models.TextField(
        _('full description'),
    )
    fee = models.DecimalField(
        _('course fee'),
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text=_('Course price in USD'),
    )
    duration_days = models.PositiveIntegerField(
        _('duration in days'),
        help_text=_('Total course duration'),
    )
    training_mode = models.CharField(
        _('training mode'),
        max_length=20,
        choices=TRAINING_MODE_CHOICES,
        default='physical',
    )
    target_audience = models.TextField(
        _('target audience'),
        blank=True,
    )
    entry_requirements = models.TextField(
        _('entry requirements'),
        blank=True,
    )
    learning_outcomes = models.TextField(
        _('learning outcomes'),
        blank=True,
        help_text=_('What students will learn'),
    )
    syllabus = models.TextField(
        _('syllabus'),
        blank=True,
    )
    image = models.ImageField(
        _('course image'),
        upload_to='courses/',
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp']),
            validate_image_upload,
        ],
    )
    featured = models.BooleanField(_('featured on website'), default=False)
    published = models.BooleanField(
        _('published'),
        default=False,
        help_text=_('Course visible on website'),
    )

    class Meta:
        verbose_name = _('Course')
        verbose_name_plural = _('Courses')
        ordering = ['name']
        indexes = [
            models.Index(fields=['published', 'name']),
            models.Index(fields=['category']),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
                self.slug = unique_slug(self, self.name)
        super().save(*args, **kwargs)


class Intake(TimeStampedModel):
    """
    Training intake/cohort for a course.
    
    Students enroll in a specific intake for a course.
    """

    STATUS_CHOICES = (
        ('draft', _('Draft')),
        ('open', _('Open for Applications')),
        ('almost_full', _('Almost Full')),
        ('full', _('Full')),
        ('in_progress', _('In Progress')),
        ('completed', _('Completed')),
        ('cancelled', _('Cancelled')),
    )

    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name='intakes',
    )
    code = models.CharField(
        _('intake code'),
        max_length=50,
        unique=True,
        help_text=_('Unique identifier for this intake'),
    )
    instructor = models.ForeignKey(
        Instructor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='intakes',
    )
    start_date = models.DateField(
        _('start date'),
    )
    end_date = models.DateField(
        _('end date'),
    )
    training_days = models.CharField(
        _('training days'),
        max_length=100,
        help_text=_('e.g., Monday-Friday'),
    )
    start_time = models.TimeField(
        _('start time'),
    )
    end_time = models.TimeField(
        _('end time'),
    )
    venue = models.CharField(
        _('venue/location'),
        max_length=255,
    )
    max_capacity = models.PositiveIntegerField(
        _('maximum capacity'),
        help_text=_('Maximum number of students'),
    )
    application_closing_date = models.DateField(
        _('application closing date'),
    )
    application_open_date = models.DateField(
        _('application opening date'),
        null=True,
        blank=True,
    )
    training_mode = models.CharField(
        _('training mode'),
        max_length=20,
        choices=Course.TRAINING_MODE_CHOICES,
    )
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=STATUS_CHOICES,
        default='draft',
    )

    class Meta:
        verbose_name = _('Intake')
        verbose_name_plural = _('Intakes')
        ordering = ['-start_date']
        unique_together = ('course', 'code')
        indexes = [
            models.Index(fields=['status', 'start_date']),
            models.Index(fields=['course', 'status']),
        ]

    def __str__(self):
        return f'{self.course.name} - {self.code}'

    def clean(self):
        super().clean()
        errors = {}
        if self.end_date and self.start_date and self.end_date < self.start_date:
            errors['end_date'] = _('End date must be on or after the start date.')
        if (
            self.application_open_date
            and self.application_closing_date
            and self.application_open_date > self.application_closing_date
        ):
            errors['application_open_date'] = _(
                'Applications cannot open after the closing date.'
            )
        if (
            self.pk
            and self.max_capacity
            and self.max_capacity < self.enrollment_count
        ):
            errors['max_capacity'] = _(
                'Capacity cannot be lower than the current enrolled student count.'
            )
        if errors:
            raise ValidationError(errors)

    @property
    def available_spots(self):
        """Calculate available enrollment spots."""
        from apps.admissions.models import Enrollment
        enrolled_count = Enrollment.objects.filter(
            intake=self,
            status='enrolled'
        ).count()
        return max(0, self.max_capacity - enrolled_count)

    @property
    def is_full(self):
        """Check if intake has reached capacity."""
        return self.available_spots == 0

    @property
    def enrollment_count(self):
        """Get current enrollment count."""
        from apps.admissions.models import Enrollment
        return Enrollment.objects.filter(
            intake=self,
            status='enrolled'
        ).count()

    @property
    def is_application_open(self):
        today = timezone.localdate()
        opens = not self.application_open_date or self.application_open_date <= today
        return (
            self.status in {'open', 'almost_full'}
            and opens
            and self.application_closing_date >= today
            and self.available_spots > 0
        )
