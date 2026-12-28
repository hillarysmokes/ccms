import csv
from datetime import date

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.admissions.models import Application, Enrollment, Student
from apps.finance.models import Invoice

ADMIN_GROUPS = ('Super Administrator', 'College Administrator')


def _require_general_reports(user):
    if not user.is_superuser and not (
        user.is_staff
        and (
            user.has_perm('reports.view_reports')
            or user.groups.filter(name__in=ADMIN_GROUPS).exists()
        )
    ):
        raise PermissionDenied


def _safe_csv_cell(value):
    if isinstance(value, str) and value.lstrip(' \t\r\n')[:1] in {'=', '+', '-', '@'}:
        return "'" + value
    return value


def _csv_response(filename, header, rows):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(
        tuple(_safe_csv_cell(value) for value in row)
        for row in rows
    )
    return response


@login_required
@require_GET
def dashboard(request):
    _require_general_reports(request.user)
    return render(request, 'reports/dashboard.html', {
        'application_count': Application.objects.count(),
        'student_count': Student.objects.count(),
        'enrollment_count': Enrollment.objects.count(),
        'invoice_count': Invoice.objects.exclude(
            status__in=('draft', 'cancelled')
        ).count(),
    })


@login_required
@require_GET
def admissions_csv(request):
    if not (
        request.user.is_superuser
        or (
            request.user.is_staff
            and (
                request.user.has_perm('admissions.view_application')
                or request.user.groups.filter(
                    name__in=(
                        'Super Administrator',
                        'College Administrator',
                        'Admissions Officer',
                    )
                ).exists()
            )
        )
    ):
        raise PermissionDenied
    applications = Application.objects.select_related(
        'user',
        'course',
        'intake',
    ).order_by('submitted_date')
    return _csv_response(
        f'ccms-admissions-{date.today():%Y%m%d}.csv',
        (
            'Reference',
            'Submitted',
            'Applicant',
            'Email',
            'Course',
            'Intake',
            'Status',
        ),
        (
            (
                application.reference_number,
                application.submitted_date.isoformat(),
                application.applicant_name or application.user.get_full_name(),
                application.applicant_email or application.user.email,
                application.course.name,
                application.intake.code,
                application.status,
            )
            for application in applications
        ),
    )


@login_required
@require_GET
def finance_csv(request):
    if not (
        request.user.is_superuser
        or (
            request.user.is_staff
            and (
                request.user.has_perm('finance.view_invoice')
                or request.user.groups.filter(
                    name__in=(
                        'Super Administrator',
                        'College Administrator',
                        'Finance Officer',
                    )
                ).exists()
            )
        )
    ):
        raise PermissionDenied
    invoices = Invoice.objects.select_related(
        'student',
        'student__user',
    ).exclude(
        status__in=('draft', 'cancelled'),
    ).order_by('created_at')
    return _csv_response(
        f'ccms-finance-{date.today():%Y%m%d}.csv',
        (
            'Invoice',
            'Student ID',
            'Student',
            'Status',
            'Currency',
            'Total',
            'Paid',
            'Balance',
        ),
        (
            (
                invoice.invoice_number,
                invoice.student.student_id,
                invoice.student.user.get_full_name(),
                invoice.status,
                invoice.currency,
                invoice.total_amount,
                invoice.paid_amount,
                invoice.balance_due,
            )
            for invoice in invoices
        ),
    )
