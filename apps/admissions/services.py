from secrets import token_hex

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.courses.models import Intake
from apps.core.models import AuditLog

from .models import Application, Enrollment, Student


class DuplicateApplicationError(ValidationError):
    pass


def submit_application(
    user,
    draft,
    uploaded_document=None,
):
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        intake = Intake.objects.select_for_update().select_related(
            'course'
        ).get(pk=draft.selected_intake_id)
        if not intake.course.published or not intake.is_application_open:
            raise ValidationError('This intake is no longer accepting applications.')
        if Application.objects.filter(user=user, intake=intake).exists():
            raise DuplicateApplicationError(
                'You already have an application for this intake.'
            )
        deposit = None
        if not Application.objects.filter(user=user).exists():
            from apps.payments.models import FirstApplicationDeposit
            from apps.payments.paynow import deposit_verified

            deposit = FirstApplicationDeposit.objects.select_for_update().filter(user=user).first()
            if not deposit_verified(deposit):
                raise ValidationError(
                    'A verified USD 10 first-course deposit is required before submission.'
                )
            if intake.course.fee < deposit.amount:
                raise ValidationError('Contact admissions: course fees are below the deposit.')

        reference = None
        application = None
        for _ in range(5):
            reference = f'APP{timezone.now():%Y%m%d}{token_hex(6).upper()}'
            try:
                with transaction.atomic():
                    application = Application.objects.create(
                        user=user,
                        reference_number=reference,
                        registration_draft=draft,
                        course=intake.course,
                        intake=intake,
                        status='submitted',
                        applicant_name=draft.full_name,
                        applicant_email=draft.email,
                        applicant_phone=draft.phone,
                        residential_area=draft.residential_area,
                        address=draft.address,
                        education_level=draft.education_level,
                        previous_experience=draft.previous_experience,
                        enrollment_reason=draft.enrollment_reason,
                        emergency_contact_name=draft.emergency_contact_name,
                        emergency_contact_phone=draft.emergency_contact_phone,
                    )
                break
            except IntegrityError:
                if Application.objects.filter(user=user, intake=intake).exists():
                    raise DuplicateApplicationError(
                        'You already have an application for this intake.'
                    )
        if application is None:
            raise RuntimeError('Unable to allocate a unique application reference.')

        if deposit:
            deposit.application = application
            deposit.save(update_fields=('application', 'updated_at'))

        if uploaded_document:
            from .models import ApplicationDocument

            ApplicationDocument.objects.create(
                application=application,
                uploaded_by=user,
                file=uploaded_document,
            )
        draft.completed = True
        draft.save(update_fields=('completed', 'updated_at'))
        AuditLog.objects.create(
            user=user,
            action='application_submit',
            entity_type='Application',
            entity_id=str(application.pk),
            description='Admission application submitted.',
            details={
                'reference': application.reference_number,
                'course': application.course.name,
                'intake': intake.code,
            },
        )
        return application


def _new_student_number():
    year = timezone.localdate().year
    for _ in range(5):
        candidate = f'CC{year}{token_hex(4).upper()}'
        if not Student.objects.filter(student_id=candidate).exists():
            return candidate
    raise RuntimeError('Unable to allocate a unique student number.')


@transaction.atomic
def accept_application(application_id, reviewer, reviewer_notes=''):
    application = Application.objects.select_for_update().select_related(
        'registration_draft',
        'user',
        'course',
    ).get(pk=application_id)
    intake = Intake.objects.select_for_update().get(pk=application.intake_id)
    previous_status = application.status
    now = timezone.now()
    if application.status in {'rejected', 'withdrawn'}:
        raise ValidationError('This application cannot be accepted from its current status.')
    from apps.payments.models import FirstApplicationDeposit
    from apps.payments.paynow import deposit_verified

    deposit = FirstApplicationDeposit.objects.select_for_update().filter(
        application=application,
    ).first()
    if deposit and (
        not deposit_verified(deposit) or application.course.fee < deposit.amount
    ):
        raise ValidationError('The application deposit requires financial reconciliation.')
    existing_enrollment = Enrollment.objects.filter(
        student__user=application.user,
        intake=intake,
        status='enrolled',
    ).select_related('student').first()
    if existing_enrollment:
        application.status = 'accepted'
        application.reviewed_by = reviewer
        application.reviewed_date = now
        application.reviewer_notes = reviewer_notes.strip()
        application.save(update_fields=(
            'status', 'reviewed_by', 'reviewed_date', 'reviewer_notes', 'updated_at',
        ))
        if previous_status not in {'accepted', 'approved'}:
            AuditLog.objects.create(
                user=reviewer,
                action='application_approve',
                entity_type='Application',
                entity_id=str(application.pk),
                description='Admission application accepted.',
                details={'reference': application.reference_number, 'status': 'accepted'},
            )
        return existing_enrollment.student
    draft = application.registration_draft
    if not draft:
        raise ValidationError('The application is missing its registration details.')
    student = Student.objects.filter(user=application.user).first()
    if not student:
        student = Student.objects.create(
            user=application.user,
            student_id=_new_student_number(),
            date_of_birth=draft.date_of_birth,
            gender=draft.gender,
            phone=draft.phone,
            whatsapp=draft.whatsapp,
            residential_area=draft.residential_area,
            address=draft.address,
            emergency_contact_name=draft.emergency_contact_name,
            emergency_contact_phone=draft.emergency_contact_phone,
            admission_application=application,
            status='active',
            active=True,
        )
    elif not student.admission_application_id:
        student.admission_application = application
        student.save(update_fields=('admission_application', 'updated_at'))
    application.status = 'accepted'
    application.reviewed_by = reviewer
    application.reviewed_date = now
    application.reviewer_notes = reviewer_notes.strip()
    application.save(update_fields=(
        'status', 'reviewed_by', 'reviewed_date', 'reviewer_notes', 'updated_at',
    ))
    waitlisted = False
    if application.course.fee > 0:
        from apps.finance.services import issue_application_invoice

        issue_application_invoice(application.pk, student, reviewer)
        application.refresh_from_db(fields=('status',))
        waitlisted = application.status == 'waitlisted'
    else:
        enrollment_count = Enrollment.objects.filter(
            intake=intake,
            status='enrolled',
        ).count()
        status = 'enrolled' if enrollment_count < intake.max_capacity else 'on_waitlist'
        enrollment, created = Enrollment.objects.get_or_create(
            student=student,
            intake=intake,
            defaults={'status': status},
        )
        if not created and enrollment.status not in {'enrolled', 'on_waitlist'}:
            raise ValidationError(
                'This student has an existing non-active enrollment for the intake.'
            )
        if status == 'on_waitlist':
            waitlisted = True
            application.status = 'waitlisted'
            application.save(update_fields=('status', 'updated_at'))
    if previous_status not in {'accepted', 'approved'}:
        AuditLog.objects.create(
            user=reviewer,
            action='application_approve',
            entity_type='Application',
            entity_id=str(application.pk),
            description='Admission application accepted.',
            details={
                'reference': application.reference_number,
                'status': application.status,
            },
        )
    return None if waitlisted else student


def review_application(application, reviewer, status, reviewer_notes='', rejection_reason=''):
    allowed_statuses = {
        'under_review',
        'awaiting_documents',
        'accepted',
        'rejected',
        'waitlisted',
    }
    if status not in allowed_statuses:
        raise ValidationError('Choose a valid application decision.')
    if status == 'rejected' and not rejection_reason.strip():
        raise ValidationError('Provide a reason when rejecting an application.')
    if status == 'accepted':
        return accept_application(application.pk, reviewer, reviewer_notes)
    with transaction.atomic():
        locked = Application.objects.select_for_update().get(pk=application.pk)
        allowed_transitions = {
            'submitted': {'under_review', 'awaiting_documents', 'rejected', 'waitlisted'},
            'under_review': {'awaiting_documents', 'rejected', 'waitlisted'},
            'awaiting_documents': {'under_review', 'rejected', 'waitlisted'},
            'waitlisted': {'under_review', 'rejected', 'withdrawn'},
            'accepted': {'withdrawn'},
            'approved': {'withdrawn'},
            'rejected': set(),
            'withdrawn': set(),
        }
        if status not in allowed_transitions.get(locked.status, set()):
            raise ValidationError('That decision is not allowed from the current status.')
        locked.status = status
        locked.reviewed_by = reviewer
        locked.reviewed_date = timezone.now()
        locked.reviewer_notes = reviewer_notes.strip()
        locked.rejection_reason = rejection_reason.strip() if status == 'rejected' else ''
        locked.save(update_fields=(
            'status',
            'reviewed_by',
            'reviewed_date',
            'reviewer_notes',
            'rejection_reason',
            'updated_at',
        ))
        AuditLog.objects.create(
            user=reviewer,
            action='application_reject' if status == 'rejected' else 'application_update',
            entity_type='Application',
            entity_id=str(locked.pk),
            description='Admission application decision recorded.',
            details={
                'reference': locked.reference_number,
                'status': status,
            },
        )
    return None
