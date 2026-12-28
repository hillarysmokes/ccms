from uuid import uuid4
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.admissions.models import Enrollment
from apps.core.models import TimeStampedModel
from apps.courses.models import Intake


class Assessment(TimeStampedModel):
    intake = models.ForeignKey(Intake, on_delete=models.PROTECT, related_name='assessments')
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    due_date = models.DateField()
    maximum_score = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    weight = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('100.00'),
        validators=[
            MinValueValidator(Decimal('0.01')),
            MaxValueValidator(Decimal('100.00')),
        ],
        help_text=_('Contribution to the final course grade, in percent.'),
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='assessments_created',
    )

    class Meta:
        ordering = ('due_date', 'title')
        constraints = [
            models.UniqueConstraint(
                fields=('intake', 'title'),
                name='unique_assessment_title_per_intake',
            )
        ]

    def clean(self):
        super().clean()
        if self.due_date and self.intake_id:
            if not self.intake.start_date <= self.due_date <= self.intake.end_date:
                raise ValidationError({
                    'due_date': _('Assessment date must fall within the intake dates.')
                })
            allocated_weight = Assessment.objects.filter(
                intake_id=self.intake_id,
            ).exclude(pk=self.pk).aggregate(total=Sum('weight'))['total'] or Decimal('0.00')
            if allocated_weight + self.weight > Decimal('100.00'):
                raise ValidationError({
                    'weight': _('Assessment weights for an intake cannot exceed 100%.')
                })

    def __str__(self):
        return f'{self.title} ({self.intake.code})'


class Attendance(TimeStampedModel):
    STATUS_CHOICES = (
        ('present', _('Present')),
        ('late', _('Late')),
        ('absent', _('Absent')),
        ('excused', _('Excused')),
    )

    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.PROTECT,
        related_name='attendance_records',
    )
    attendance_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    notes = models.CharField(max_length=255, blank=True)
    marked_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='attendance_marked',
    )

    class Meta:
        ordering = ('-attendance_date', 'enrollment__student__student_id')
        constraints = [
            models.UniqueConstraint(
                fields=('enrollment', 'attendance_date'),
                name='unique_attendance_per_enrollment_date',
            )
        ]

    def clean(self):
        super().clean()
        if self.enrollment_id and self.attendance_date:
            intake = self.enrollment.intake
            if not intake.start_date <= self.attendance_date <= intake.end_date:
                raise ValidationError({
                    'attendance_date': _('Attendance date must fall within the intake dates.')
                })
            if self.attendance_date > timezone.localdate():
                raise ValidationError({
                    'attendance_date': _('Attendance cannot be recorded for a future date.')
                })
            if self.enrollment.status not in {'enrolled', 'completed'}:
                raise ValidationError({
                    'enrollment': _('Only enrolled students can have attendance records.')
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class Grade(TimeStampedModel):
    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.PROTECT,
        related_name='grades',
    )
    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.PROTECT,
        related_name='grades',
    )
    score = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='grades_recorded',
    )

    class Meta:
        ordering = ('enrollment__student__student_id',)
        constraints = [
            models.UniqueConstraint(
                fields=('assessment', 'enrollment'),
                name='unique_grade_per_assessment_enrollment',
            )
        ]

    def clean(self):
        super().clean()
        if self.assessment_id and self.enrollment_id:
            if self.assessment.intake_id != self.enrollment.intake_id:
                raise ValidationError({
                    'enrollment': _('The student is not enrolled in this assessment intake.')
                })
            if self.enrollment.status not in {'enrolled', 'completed'}:
                raise ValidationError({
                    'enrollment': _('Only enrolled students can receive grades.')
                })
            if self.score is not None and self.score > self.assessment.maximum_score:
                raise ValidationError({
                    'score': _('Score cannot exceed the assessment maximum.')
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def percentage(self):
        if not self.assessment.maximum_score:
            return Decimal('0.00')
        return (self.score / self.assessment.maximum_score * 100).quantize(
            Decimal('0.01')
        )

    def __str__(self):
        return f'{self.assessment.title}: {self.score}'


class Certificate(TimeStampedModel):
    enrollment = models.OneToOneField(
        Enrollment,
        on_delete=models.PROTECT,
        related_name='certificate',
    )
    certificate_number = models.CharField(max_length=40, unique=True, blank=True)
    issued_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='certificates_issued',
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='certificates_revoked',
        null=True,
        blank=True,
    )
    revocation_reason = models.TextField(blank=True)

    class Meta:
        ordering = ('-created_at',)

    def clean(self):
        super().clean()
        if self.enrollment_id and self.enrollment.status != 'completed':
            raise ValidationError(_('Certificates can only be issued for completed courses.'))
        if self.revoked_at and not self.revocation_reason.strip():
            raise ValidationError({'revocation_reason': _('Provide a revocation reason.')})

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(_('Issued certificates cannot be edited.'))
        if not self.certificate_number:
            self.certificate_number = (
                f'CERT{timezone.localdate():%Y}{uuid4().hex[:12].upper()}'
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(_('Issued certificates cannot be deleted.'))
