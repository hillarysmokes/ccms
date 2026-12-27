"""
Course management models.

Courses are the main offerings of the college with intakes for enrollment.
"""

from decimal import Decimal

from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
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
            self.slug = slugify(self.name)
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
