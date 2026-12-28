"""
Website models for public-facing college website.

Includes courses, categories, announcements, and contact submissions.
"""

from django.db import models
from django.core.validators import MaxValueValidator, MinValueValidator
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.core.utils import unique_slug


class CourseCategory(TimeStampedModel):
    """
    Course categories for organizing courses.
    
    Examples: Digital Foundations, Office Skills, AI, Digital Business
    """

    name = models.CharField(
        _('category name'),
        max_length=100,
        unique=True,
    )
    slug = models.SlugField(
        _('URL slug'),
        unique=True,
        blank=True,
        help_text=_('Auto-generated from name if left blank'),
    )
    description = models.TextField(
        _('description'),
        blank=True,
    )

    class Meta:
        verbose_name = _('Course Category')
        verbose_name_plural = _('Course Categories')
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        super().save(*args, **kwargs)


class Announcement(TimeStampedModel):
    """
    College announcements, news, and events for public display.
    
    Can be scheduled for future publication.
    """

    CATEGORY_CHOICES = (
        ('announcement', _('Announcement')),
        ('news', _('News')),
        ('event', _('Event')),
    )

    title = models.CharField(
        _('title'),
        max_length=255,
    )
    slug = models.SlugField(
        _('URL slug'),
        unique=True,
        blank=True,
        help_text=_('Auto-generated from title if left blank'),
    )
    category = models.CharField(
        _('category'),
        max_length=20,
        choices=CATEGORY_CHOICES,
        default='announcement',
    )
    excerpt = models.CharField(
        _('excerpt'),
        max_length=500,
        help_text=_('Short summary for listing pages'),
    )
    body = models.TextField(
        _('body content'),
    )
    featured = models.BooleanField(
        _('featured'),
        default=False,
        help_text=_('Display prominently on homepage'),
    )
    published = models.BooleanField(
        _('published'),
        default=False,
    )
    published_date = models.DateTimeField(
        _('published date'),
        null=True,
        blank=True,
        help_text=_('Can be future-dated for scheduled publication'),
    )

    class Meta:
        verbose_name = _('Announcement')
        verbose_name_plural = _('Announcements')
        ordering = ['-published_date', '-created_at']
        indexes = [
            models.Index(fields=['published', 'published_date']),
            models.Index(fields=['featured', '-published_date']),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.title)
        super().save(*args, **kwargs)


class ContactSubmission(TimeStampedModel):
    """
    Contact form submissions from public website.
    
    Stored for follow-up and analytics.
    """

    name = models.CharField(
        _('name'),
        max_length=255,
    )
    email = models.EmailField(
        _('email'),
    )
    phone = models.CharField(
        _('phone'),
        max_length=20,
        blank=True,
    )
    subject = models.CharField(
        _('subject'),
        max_length=255,
    )
    message = models.TextField(
        _('message'),
    )
    responded = models.BooleanField(
        _('responded'),
        default=False,
    )
    response_notes = models.TextField(
        _('response notes'),
        blank=True,
        help_text=_('Internal notes for staff follow-up'),
    )

    class Meta:
        verbose_name = _('Contact Submission')
        verbose_name_plural = _('Contact Submissions')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['responded', '-created_at']),
            models.Index(fields=['email']),
        ]

    def __str__(self):
        return f'{self.name} - {self.subject}'


class CollegePage(TimeStampedModel):
    title = models.CharField(_('title'), max_length=200)
    slug = models.SlugField(_('URL slug'), max_length=100, unique=True, blank=True)
    body = models.TextField(_('page content'))
    meta_description = models.CharField(_('meta description'), max_length=320, blank=True)
    published = models.BooleanField(_('published'), default=False)

    class Meta:
        ordering = ['title']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.title)
        super().save(*args, **kwargs)


class FAQ(TimeStampedModel):
    question = models.CharField(_('question'), max_length=255)
    answer = models.TextField(_('answer'))
    position = models.PositiveSmallIntegerField(
        _('display order'),
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(1000)],
    )
    published = models.BooleanField(_('published'), default=True)

    class Meta:
        ordering = ['position', 'question']
        verbose_name = _('frequently asked question')
        verbose_name_plural = _('frequently asked questions')

    def __str__(self):
        return self.question
