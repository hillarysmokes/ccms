from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.models import AuditLog

from .models import Certificate


@transaction.atomic
def issue_certificate(enrollment_id, actor):
    from apps.admissions.models import Enrollment

    enrollment = Enrollment.objects.select_for_update().select_related(
        'student',
        'student__user',
        'intake__course',
    ).get(pk=enrollment_id)
    if enrollment.status != 'completed':
        raise ValidationError('Certificates can only be issued after course completion.')
    certificate, created = Certificate.objects.get_or_create(
        enrollment=enrollment,
        defaults={'issued_by': actor},
    )
    if created:
        AuditLog.objects.create(
            user=actor,
            action='certificate_issue',
            entity_type='Certificate',
            entity_id=str(certificate.pk),
            description='Course completion certificate issued.',
            details={'certificate_number': certificate.certificate_number},
        )
    return certificate


@transaction.atomic
def revoke_certificate(certificate_id, actor, reason):
    reason = reason.strip()
    if not reason:
        raise ValidationError('Provide a reason for revoking the certificate.')
    certificate = Certificate.objects.select_for_update().get(pk=certificate_id)
    if certificate.revoked_at:
        raise ValidationError('This certificate has already been revoked.')
    now = timezone.now()
    Certificate.objects.filter(pk=certificate.pk).update(
        revoked_at=now,
        revoked_by=actor,
        revocation_reason=reason,
        updated_at=now,
    )
    AuditLog.objects.create(
        user=actor,
        action='certificate_revoke',
        entity_type='Certificate',
        entity_id=str(certificate.pk),
        description='Course completion certificate revoked.',
        details={'certificate_number': certificate.certificate_number, 'reason': reason},
    )
    certificate.refresh_from_db()
    return certificate
