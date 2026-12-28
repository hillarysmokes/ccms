from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from .forms import LoginForm, RegistrationForm
from .models import LoginAttempt

MAX_LOGIN_FAILURES = 5
LOGIN_LOCK_MINUTES = 15


def _login_attempt_key(request, username):
    address = request.META.get('REMOTE_ADDR', 'unknown')
    return salted_hmac(
        'ccms.login-throttle',
        f'{address}\0{username.strip().casefold()}',
    ).hexdigest()


def _locked_attempt(request, username):
    key = _login_attempt_key(request, username)
    attempt = LoginAttempt.objects.filter(key=key).first()
    return bool(
        attempt
        and attempt.locked_until
        and attempt.locked_until > timezone.now()
    )


def _record_login_failure(request, username):
    key = _login_attempt_key(request, username)
    now = timezone.now()
    with transaction.atomic():
        LoginAttempt.objects.get_or_create(key=key)
        attempt = LoginAttempt.objects.select_for_update().get(key=key)
        if attempt.updated_at < now - timedelta(minutes=LOGIN_LOCK_MINUTES):
            attempt.failures = 0
            attempt.locked_until = None
        attempt.failures += 1
        if attempt.failures >= MAX_LOGIN_FAILURES:
            attempt.locked_until = now + timedelta(minutes=LOGIN_LOCK_MINUTES)
        attempt.save(update_fields=('failures', 'locked_until', 'updated_at'))


@require_http_methods(['GET', 'POST'])
def login_view(request):
    if request.user.is_authenticated:
        return redirect('website:home')
    form = LoginForm(request=request, data=request.POST or None)
    if request.method == 'POST':
        username = request.POST.get('username', '')
        if _locked_attempt(request, username):
            form.add_error(None, 'Too many unsuccessful attempts. Try again in 15 minutes.')
        elif form.is_valid():
            user = form.get_user()
            LoginAttempt.objects.filter(
                key=_login_attempt_key(request, username)
            ).delete()
            login(request, user)
            destination = request.POST.get('next') or request.GET.get('next')
            if destination and url_has_allowed_host_and_scheme(
                destination,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(destination)
            return redirect('website:home')
        else:
            _record_login_failure(request, username)
    return render(request, 'accounts/auth.html', {
        'form': form,
        'mode': 'login',
        'next': request.POST.get('next') or request.GET.get('next', ''),
    })


@require_http_methods(['GET', 'POST'])
def register(request):
    if request.user.is_authenticated:
        return redirect('website:home')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            user = form.save()
            student_group, _ = Group.objects.get_or_create(name='Student')
            user.groups.add(student_group)
        login(request, user)
        messages.success(request, 'Your account is ready.')
        destination = request.POST.get('next') or request.GET.get('next')
        if destination and url_has_allowed_host_and_scheme(
            destination,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(destination)
        return redirect('website:home')
    return render(request, 'accounts/auth.html', {
        'form': form,
        'mode': 'register',
        'next': request.POST.get('next') or request.GET.get('next', ''),
    })


@require_POST
@login_required
def logout_view(request):
    logout(request)
    messages.success(request, 'You have signed out.')
    return redirect('website:home')
