from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.core.models import AuditLog

from .forms import NotificationForm
from .models import Notification

COMMUNICATION_GROUPS = (
    'Super Administrator',
    'College Administrator',
    'Communications Officer',
)


def _can_manage_communications(user):
    return bool(
        user.is_superuser
        or (
            user.is_staff
            and (
                user.has_module_perms('communications')
                or user.groups.filter(name__in=COMMUNICATION_GROUPS).exists()
            )
        )
    )


def _require_communications(user, permission=None):
    if not _can_manage_communications(user):
        raise PermissionDenied
    if (
        permission
        and not user.is_superuser
        and not user.groups.filter(name__in=COMMUNICATION_GROUPS).exists()
        and not user.has_perm(permission)
    ):
        raise PermissionDenied


@login_required
@require_GET
def inbox(request):
    notifications = Notification.objects.filter(
        recipient=request.user,
    )
    return render(request, 'communications/inbox.html', {
        'page_obj': Paginator(notifications, 25).get_page(request.GET.get('page')),
        'unread_count': notifications.filter(read_at__isnull=True).count(),
    })


@login_required
@require_POST
def mark_read(request, notification_id):
    notification = get_object_or_404(
        Notification.objects.filter(recipient=request.user),
        pk=notification_id,
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=('read_at', 'updated_at'))
    if notification.link and url_has_allowed_host_and_scheme(
        notification.link,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(notification.link)
    return redirect('communications:inbox')


@login_required
@require_GET
def sent_list(request):
    _require_communications(request.user)
    notifications = Notification.objects.filter(
        sent_by=request.user,
    ).select_related('recipient')
    return render(request, 'communications/sent_list.html', {
        'page_obj': Paginator(notifications, 25).get_page(request.GET.get('page')),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def compose(request):
    _require_communications(request.user, 'communications.add_notification')
    form = NotificationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        notification = form.save(commit=False)
        notification.sent_by = request.user
        notification.save()
        AuditLog.objects.create(
            user=request.user,
            action='notification_send',
            entity_type='Notification',
            entity_id=str(notification.pk),
            description='In-app notification created.',
            details={
                'recipient_id': notification.recipient_id,
                'title': notification.title,
            },
        )
        recipient_email = notification.recipient.email
        if recipient_email:
            delivered = send_mail(
                subject=f'{settings.COLLEGE_NAME}: {notification.title}',
                message=notification.body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=(recipient_email,),
                fail_silently=False,
            )
            if delivered:
                notification.email_sent_at = timezone.now()
                notification.save(update_fields=('email_sent_at', 'updated_at'))
                messages.success(request, 'Notification and email sent.')
            else:
                messages.warning(
                    request,
                    'The in-app notification was saved, but the email backend sent no message.',
                )
        else:
            messages.warning(
                request,
                'The in-app notification was saved; this account has no email address.',
            )
        return redirect('communications:sent-list')
    return render(request, 'communications/compose.html', {'form': form})
