from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from apps.admissions.models import Application, Student
from apps.core.models import AuditLog

from .forms import StaffProfileForm
from .models import StaffProfile

ADMIN_GROUPS = ('Super Administrator', 'College Administrator', 'HR Officer')


def _can_manage_staff(user):
    return bool(
        user.is_superuser
        or (
            user.is_staff
            and (
                user.has_perm('staff.view_staffprofile')
                or user.groups.filter(name__in=ADMIN_GROUPS).exists()
            )
        )
    )


def _require_staff_admin(user, permission=None):
    if not _can_manage_staff(user):
        raise PermissionDenied
    if (
        permission
        and not user.is_superuser
        and not user.groups.filter(name__in=ADMIN_GROUPS).exists()
        and not user.has_perm(permission)
    ):
        raise PermissionDenied


@login_required
@require_GET
def dashboard(request):
    _require_staff_admin(request.user)
    return render(request, 'staff/dashboard.html', {
        'staff_count': StaffProfile.objects.count(),
        'active_staff_count': StaffProfile.objects.filter(status='active').count(),
        'student_count': Student.objects.count(),
        'pending_applications': Application.objects.filter(
            status__in=('submitted', 'under_review', 'awaiting_documents')
        ).count(),
        'recent_staff': StaffProfile.objects.select_related('user')[:8],
    })


@login_required
@require_GET
def profile_list(request):
    _require_staff_admin(request.user)
    profiles = StaffProfile.objects.select_related('user')
    query = request.GET.get('q', '').strip()[:100]
    if query:
        profiles = profiles.filter(
            Q(staff_id__icontains=query)
            | Q(job_title__icontains=query)
            | Q(department__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
        )
    return render(request, 'staff/profile_list.html', {
        'page_obj': Paginator(profiles.order_by('user__last_name'), 25).get_page(
            request.GET.get('page')
        ),
        'query': query,
    })


@login_required
@require_GET
def my_profile(request):
    profile = get_object_or_404(
        StaffProfile.objects.select_related('user'),
        user=request.user,
    )
    return render(request, 'staff/profile_detail.html', {
        'profile': profile,
        'is_owner': True,
    })


@login_required
@require_GET
def profile_detail(request, profile_id):
    profile = get_object_or_404(
        StaffProfile.objects.select_related('user'),
        pk=profile_id,
    )
    is_owner = profile.user_id == request.user.pk
    if not is_owner and not _can_manage_staff(request.user):
        raise PermissionDenied
    return render(request, 'staff/profile_detail.html', {
        'profile': profile,
        'is_owner': is_owner,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def profile_create(request):
    _require_staff_admin(request.user, 'staff.add_staffprofile')
    form = StaffProfileForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        profile = form.save()
        AuditLog.objects.create(
            user=request.user,
            action='staff_profile_create',
            entity_type='StaffProfile',
            entity_id=str(profile.pk),
            description='Staff profile created.',
            details={'staff_id': profile.staff_id},
        )
        messages.success(request, f'Staff profile {profile.staff_id} created.')
        return redirect('staff:profile-detail', profile_id=profile.pk)
    return render(request, 'staff/profile_form.html', {
        'form': form,
        'title': 'Add staff profile',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def profile_edit(request, profile_id):
    _require_staff_admin(request.user, 'staff.change_staffprofile')
    profile = get_object_or_404(StaffProfile, pk=profile_id)
    form = StaffProfileForm(request.POST or None, instance=profile)
    if request.method == 'POST' and form.is_valid():
        profile = form.save()
        AuditLog.objects.create(
            user=request.user,
            action='staff_profile_update',
            entity_type='StaffProfile',
            entity_id=str(profile.pk),
            description='Staff profile updated.',
            details={'staff_id': profile.staff_id},
        )
        messages.success(request, f'Staff profile {profile.staff_id} updated.')
        return redirect('staff:profile-detail', profile_id=profile.pk)
    return render(request, 'staff/profile_form.html', {
        'form': form,
        'profile': profile,
        'title': 'Edit staff profile',
    })
