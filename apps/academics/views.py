from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.admissions.models import Enrollment
from apps.core.models import AuditLog
from apps.courses.models import Intake

from .forms import (
    AssessmentForm,
    AttendanceForm,
    CertificateRevocationForm,
    GradeForm,
)
from .models import Assessment, Attendance, Certificate, Grade
from .services import issue_certificate, revoke_certificate

ACADEMIC_GROUPS = ('Super Administrator', 'College Administrator', 'Academic Officer')


def _can_manage_academics(user):
    return bool(
        user.is_superuser
        or (
            user.is_staff
            and (
                user.has_module_perms('academics')
                or user.groups.filter(name__in=ACADEMIC_GROUPS).exists()
            )
        )
    )


def _require_academic_staff(user, permission=None):
    if not _can_manage_academics(user):
        raise PermissionDenied
    if (
        permission
        and not user.is_superuser
        and not user.groups.filter(name__in=ACADEMIC_GROUPS).exists()
        and not user.has_perm(permission)
    ):
        raise PermissionDenied


@login_required
@require_GET
def dashboard(request):
    _require_academic_staff(request.user)
    intakes = Intake.objects.filter(
        status__in=('open', 'almost_full', 'in_progress')
    ).select_related('course')
    return render(request, 'academics/dashboard.html', {
        'intakes': intakes,
        'assessment_count': Assessment.objects.count(),
        'attendance_count': Attendance.objects.count(),
    })


@login_required
@require_GET
def intake_detail(request, intake_id):
    _require_academic_staff(request.user)
    intake = get_object_or_404(
        Intake.objects.select_related('course'),
        pk=intake_id,
    )
    enrollments = Enrollment.objects.filter(
        intake=intake,
        status__in=('enrolled', 'completed'),
    ).select_related('student', 'student__user', 'certificate')
    return render(request, 'academics/intake_detail.html', {
        'intake': intake,
        'enrollments': enrollments,
        'assessments': intake.assessments.all(),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def attendance_record(request, enrollment_id):
    _require_academic_staff(request.user, 'academics.add_attendance')
    enrollment = get_object_or_404(
        Enrollment.objects.select_related('intake', 'student', 'student__user'),
        pk=enrollment_id,
        status__in=('enrolled', 'completed'),
    )
    attendance_date = request.GET.get('date') or request.POST.get('attendance_date')
    parsed_date = parse_date(attendance_date) if attendance_date else None
    instance = Attendance.objects.filter(
        enrollment=enrollment,
        attendance_date=parsed_date,
    ).first() if parsed_date else None
    form = AttendanceForm(request.POST or None, instance=instance)
    if request.method == 'POST' and form.is_valid():
        attendance = form.save(commit=False)
        created = attendance.pk is None
        attendance.enrollment = enrollment
        attendance.marked_by = request.user
        attendance.save()
        AuditLog.objects.create(
            user=request.user,
            action='attendance_create' if created else 'attendance_update',
            entity_type='Attendance',
            entity_id=str(attendance.pk),
            description='Attendance record saved.',
            details={
                'student_id': enrollment.student.student_id,
                'date': attendance.attendance_date.isoformat(),
                'status': attendance.status,
            },
        )
        messages.success(request, 'Attendance was recorded.')
        return redirect('academics:intake-detail', intake_id=enrollment.intake_id)
    return render(request, 'academics/attendance_form.html', {
        'form': form,
        'enrollment': enrollment,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def assessment_create(request, intake_id):
    _require_academic_staff(request.user, 'academics.add_assessment')
    intake = get_object_or_404(Intake.objects.select_related('course'), pk=intake_id)
    form = AssessmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        assessment = form.save(commit=False)
        assessment.intake = intake
        assessment.created_by = request.user
        try:
            assessment.full_clean()
            assessment.save()
        except ValidationError as error:
            form.add_error(None, error)
        else:
            AuditLog.objects.create(
                user=request.user,
                action='assessment_create',
                entity_type='Assessment',
                entity_id=str(assessment.pk),
                description='Assessment created.',
                details={
                    'intake': intake.code,
                    'title': assessment.title,
                },
            )
            messages.success(request, 'Assessment created.')
            return redirect('academics:intake-detail', intake_id=intake.pk)
    return render(request, 'academics/assessment_form.html', {
        'form': form,
        'intake': intake,
    })


@login_required
@require_GET
def assessment_detail(request, assessment_id):
    _require_academic_staff(request.user)
    assessment = get_object_or_404(
        Assessment.objects.select_related('intake', 'intake__course'),
        pk=assessment_id,
    )
    enrollments = Enrollment.objects.filter(
        intake=assessment.intake,
        status__in=('enrolled', 'completed'),
    ).select_related('student', 'student__user').prefetch_related('grades')
    return render(request, 'academics/assessment_detail.html', {
        'assessment': assessment,
        'enrollments': enrollments,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def grade_entry(request, assessment_id, enrollment_id):
    _require_academic_staff(request.user, 'academics.add_grade')
    assessment = get_object_or_404(Assessment, pk=assessment_id)
    enrollment = get_object_or_404(
        Enrollment.objects.select_related('student', 'student__user'),
        pk=enrollment_id,
        intake=assessment.intake,
        status__in=('enrolled', 'completed'),
    )
    grade = Grade.objects.filter(assessment=assessment, enrollment=enrollment).first()
    form = GradeForm(request.POST or None, instance=grade)
    if request.method == 'POST' and form.is_valid():
        grade = form.save(commit=False)
        created = grade.pk is None
        grade.assessment = assessment
        grade.enrollment = enrollment
        grade.graded_by = request.user
        try:
            grade.full_clean()
            grade.save()
        except ValidationError as error:
            form.add_error(None, error)
        else:
            AuditLog.objects.create(
                user=request.user,
                action='grade_create' if created else 'grade_update',
                entity_type='Grade',
                entity_id=str(grade.pk),
                description='Assessment grade saved.',
                details={
                    'assessment': assessment.title,
                    'student_id': enrollment.student.student_id,
                    'score': str(grade.score),
                },
            )
            messages.success(request, 'Grade saved.')
            return redirect('academics:assessment-detail', assessment_id=assessment.pk)
    return render(request, 'academics/grade_form.html', {
        'form': form,
        'assessment': assessment,
        'enrollment': enrollment,
    })


@login_required
@require_GET
def student_academics(request):
    if not hasattr(request.user, 'student_profile'):
        raise PermissionDenied
    student = request.user.student_profile
    enrollments = Enrollment.objects.filter(
        student=student,
    ).select_related('intake', 'intake__course').prefetch_related(
        'attendance_records',
        'grades__assessment',
    ).select_related('certificate')
    return render(request, 'academics/student_academics.html', {
        'student': student,
        'enrollments': enrollments,
    })


@login_required
@require_POST
def certificate_issue(request, enrollment_id):
    _require_academic_staff(request.user, 'academics.add_certificate')
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id)
    try:
        certificate = issue_certificate(enrollment.pk, request.user)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect('academics:intake-detail', intake_id=enrollment.intake_id)
    messages.success(request, f'Certificate {certificate.certificate_number} issued.')
    return redirect('academics:certificate-download', certificate_id=certificate.pk)


@login_required
@require_GET
def certificate_download(request, certificate_id):
    certificate = get_object_or_404(
        Certificate.objects.select_related(
            'enrollment__student__user',
            'enrollment__intake__course',
            'issued_by',
            'revoked_by',
        ),
        pk=certificate_id,
    )
    if (
        certificate.enrollment.student.user_id != request.user.pk
        and not _can_manage_academics(request.user)
    ):
        raise PermissionDenied

    from io import BytesIO

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    document = BytesIO()
    page = canvas.Canvas(document, pagesize=A4)
    page.setTitle(f'Certificate {certificate.certificate_number}')
    page.setFont('Helvetica-Bold', 24)
    page.drawCentredString(297, 720, 'Clyix Computer College')
    page.setFont('Helvetica-Bold', 20)
    page.drawCentredString(297, 660, 'CERTIFICATE OF COMPLETION')
    page.setFont('Helvetica', 13)
    page.drawCentredString(297, 600, 'This certifies that')
    page.setFont('Helvetica-Bold', 21)
    page.drawCentredString(
        297,
        550,
        certificate.enrollment.student.user.get_full_name()
        or certificate.enrollment.student.student_id,
    )
    page.setFont('Helvetica', 13)
    page.drawCentredString(297, 500, 'has successfully completed')
    page.setFont('Helvetica-Bold', 17)
    page.drawCentredString(297, 465, certificate.enrollment.intake.course.name)
    page.setFont('Helvetica', 10)
    page.drawCentredString(297, 110, f'Certificate number: {certificate.certificate_number}')
    page.drawCentredString(
        297,
        92,
        f'Issued {certificate.created_at:%d %B %Y}',
    )
    if certificate.revoked_at:
        page.setFillColorRGB(0.7, 0.1, 0.1)
        page.setFont('Helvetica-Bold', 18)
        page.drawCentredString(297, 390, 'REVOKED')
    page.save()
    document.seek(0)
    return FileResponse(
        document,
        as_attachment=True,
        filename=f'certificate-{certificate.certificate_number}.pdf',
        content_type='application/pdf',
    )


@login_required
@require_http_methods(['GET', 'POST'])
def certificate_revoke(request, certificate_id):
    _require_academic_staff(request.user, 'academics.change_certificate')
    certificate = get_object_or_404(
        Certificate.objects.select_related('enrollment'),
        pk=certificate_id,
    )
    form = CertificateRevocationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            revoke_certificate(
                certificate.pk,
                request.user,
                form.cleaned_data['reason'],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, 'Certificate revoked and recorded in the audit log.')
            return redirect(
                'academics:certificate-download',
                certificate_id=certificate.pk,
            )
    return render(request, 'academics/certificate_revoke.html', {
        'form': form,
        'certificate': certificate,
    })
