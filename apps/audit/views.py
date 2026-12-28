from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.core.models import AuditLog


def _can_view_audit(user):
    return bool(
        user.is_superuser
        or (
            user.is_staff
            and (
                user.has_perm('core.view_auditlog')
                or user.groups.filter(
                    name__in=('Super Administrator', 'College Administrator')
                ).exists()
            )
        )
    )


@login_required
@require_GET
def audit_log(request):
    if not _can_view_audit(request.user):
        raise PermissionDenied
    records = AuditLog.objects.select_related('user')
    action = request.GET.get('action', '').strip()
    query = request.GET.get('q', '').strip()[:100]
    if action in dict(AuditLog.ACTION_CHOICES):
        records = records.filter(action=action)
    if query:
        records = records.filter(
            Q(entity_type__icontains=query)
            | Q(entity_id__icontains=query)
            | Q(description__icontains=query)
            | Q(user__username__icontains=query)
        )
    return render(request, 'audit/audit_log.html', {
        'page_obj': Paginator(records, 50).get_page(request.GET.get('page')),
        'action_choices': AuditLog.ACTION_CHOICES,
        'selected_action': action,
        'query': query,
    })
