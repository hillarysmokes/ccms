from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET, require_http_methods

from apps.payments.models import FirstApplicationDeposit
from apps.payments.paynow import deposit_verified

from .forms import ApplicationReviewForm, ApplicationSubmissionForm
from .models import Application, ApplicationDocument, RegistrationDraft
from .services import review_application, submit_application


def _can_review(user):
    if user.is_superuser:
        return True
    if not user.is_staff:
        return False
    return (
        user.has_perm('admissions.view_application')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Admissions Officer',
            )
        ).exists()
    )


def _can_change_review(user):
    if user.is_superuser:
        return True
    if not user.is_staff:
        return False
    return (
        user.has_perm('admissions.change_application')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Admissions Officer',
            )
        ).exists()
    )


def _get_draft(user):
    draft, _ = RegistrationDraft.objects.get_or_create(
        user=user,
        defaults={
            'full_name': user.get_full_name() or user.get_username(),
            'email': user.email,
            'phone': '',
        },
    )
    return draft


def _render_apply(request, form):
    return render(request, 'admissions/apply.html', {
        'form': form,
        'deposit': FirstApplicationDeposit.objects.filter(user=request.user).first(),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def apply(request):
    draft = _get_draft(request.user)
    course_id = request.GET.get('course')
    initial = {'selected_course': course_id} if course_id else None
    form = ApplicationSubmissionForm(
        request.POST or None,
        request.FILES or None,
        instance=draft,
        initial=initial,
    )
    if request.method == 'POST':
        is_submission = 'submit_application' in request.POST
        if form.is_valid():
            draft = form.save(commit=False)
            draft.user = request.user
            draft.completed = False
            with transaction.atomic():
                draft.save()
                if not Application.objects.filter(user=request.user).exists():
                    FirstApplicationDeposit.objects.get_or_create(user=request.user)
            if not is_submission:
                if form.cleaned_data.get('supporting_document'):
                    form.add_error(
                        'supporting_document',
                        'Supporting documents are uploaded when you submit the application.',
                    )
                    return _render_apply(request, form)
                messages.success(request, 'Your application details were saved as a draft.')
                return redirect('admissions:apply')
            deposit = FirstApplicationDeposit.objects.filter(user=request.user).select_related(
                'payment'
            ).first()
            if (
                not Application.objects.filter(user=request.user).exists()
                and not deposit_verified(deposit)
            ):
                if form.cleaned_data.get('supporting_document'):
                    form.add_error(
                        'supporting_document',
                        'Your details were saved. Upload this document after your deposit '
                        'has been verified, when you submit your application.',
                    )
                    return _render_apply(request, form)
                return redirect('payments:deposit-checkout')
            try:
                application = submit_application(
                    request.user,
                    draft,
                    form.cleaned_data.get('supporting_document'),
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(
                    request,
                    f'Application submitted. Your reference is {application.reference_number}.',
                )
                return redirect(
                    'admissions:application-detail',
                    reference_number=application.reference_number,
                )
        else:
            fields_to_save = (
                'selected_course',
                'selected_intake',
                'full_name',
                'email',
                'phone',
                'whatsapp',
                'date_of_birth',
                'gender',
                'residential_area',
                'address',
                'education_level',
                'emergency_contact_name',
                'emergency_contact_phone',
                'previous_experience',
                'enrollment_reason',
            )
            for field_name in fields_to_save:
                if field_name in form.cleaned_data:
                    setattr(draft, field_name, form.cleaned_data[field_name])
            draft.save()
    return _render_apply(request, form)


@login_required
@require_GET
def application_list(request):
    applications = Application.objects.filter(
        user=request.user
    ).select_related('course', 'intake').order_by('-submitted_date')
    return render(request, 'admissions/application_list.html', {
        'applications': applications,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def application_detail(request, reference_number):
    application = get_object_or_404(
        Application.objects.select_related(
            'user',
            'course',
            'intake',
            'reviewed_by',
        ).prefetch_related('documents'),
        reference_number=reference_number,
    )
    can_review = _can_review(request.user)
    can_change = _can_change_review(request.user)
    if application.user_id != request.user.pk and not can_review:
        raise PermissionDenied

    review_form = ApplicationReviewForm(request.POST or None)
    if request.method == 'POST':
        if not can_change:
            raise PermissionDenied
        if review_form.is_valid():
            try:
                review_application(
                    application,
                    request.user,
                    review_form.cleaned_data['status'],
                    review_form.cleaned_data['reviewer_notes'],
                    review_form.cleaned_data['rejection_reason'],
                )
            except ValidationError as error:
                review_form.add_error(None, error)
            else:
                messages.success(request, 'The application decision was saved.')
                return redirect(
                    'admissions:application-detail',
                    reference_number=application.reference_number,
                )
    return render(request, 'admissions/application_detail.html', {
        'application': application,
        'can_review': can_review,
        'can_change': can_change,
        'review_form': review_form,
    })


@login_required
@require_GET
def application_document(request, document_id):
    document = get_object_or_404(
        ApplicationDocument.objects.select_related('application'),
        pk=document_id,
    )
    if (
        document.application.user_id != request.user.pk
        and not _can_review(request.user)
    ):
        raise PermissionDenied
    filename = document.file.name.rsplit('/', 1)[-1]
    return FileResponse(
        document.file.open('rb'),
        as_attachment=True,
        filename=filename,
    )


@login_required
@require_GET
def review_queue(request):
    if not _can_review(request.user):
        raise PermissionDenied
    applications = Application.objects.select_related(
        'user',
        'course',
        'intake',
    )
    status = request.GET.get('status', '').strip()
    search = request.GET.get('q', '').strip()[:100]
    if status in dict(Application.STATUS_CHOICES):
        applications = applications.filter(status=status)
    if search:
        applications = applications.filter(
            Q(reference_number__icontains=search)
            | Q(applicant_name__icontains=search)
            | Q(applicant_email__icontains=search)
            | Q(user__username__icontains=search)
        )
    page_obj = Paginator(
        applications.order_by('-submitted_date'),
        25,
    ).get_page(request.GET.get('page'))
    return render(request, 'admissions/review_queue.html', {
        'page_obj': page_obj,
        'status_choices': Application.STATUS_CHOICES,
        'selected_status': status,
        'query': search,
    })
