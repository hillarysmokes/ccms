from PIL import Image, UnidentifiedImageError
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from apps.admissions.models import Student
from apps.courses.models import Course
from apps.finance.models import Invoice

from .models import CourseEnrollment, DepositInvoice
from .services import available_credit, course_balance_invoice, ensure_student, select_course


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = (
            'phone',
            'whatsapp',
            'residential_area',
            'address',
            'emergency_contact_name',
            'emergency_contact_phone',
            'photograph',
        )
        widgets = {
            'photograph': forms.FileInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_photograph(self):
        upload = self.cleaned_data.get('photograph')
        if not upload or not hasattr(upload, 'file'):
            return upload
        if upload.size > 5 * 1024 * 1024:
            raise ValidationError('Photographs must be 5 MB or smaller.')
        try:
            with Image.open(upload) as image:
                image.verify()
                if image.format not in {'JPEG', 'PNG'}:
                    raise ValidationError('Upload a JPEG or PNG photograph.')
        except (UnidentifiedImageError, OSError) as error:
            raise ValidationError('The uploaded image is invalid.') from error
        upload.seek(0)
        return upload


def _student_for_user(user):
    return Student.objects.filter(
        user=user,
        active=True,
        status='active',
    ).first()


@login_required
def dashboard(request):
    if request.user.is_superuser:
        return redirect('student:admin-dashboard')
    student = ensure_student(request.user)
    enrollments = student.course_orders.select_related('course').exclude(status='switched')
    deposit = DepositInvoice.objects.filter(student=student).select_related('invoice').first()
    return render(request, 'students/dashboard.html', {
        'student': student,
        'enrollments': enrollments,
        'legacy_enrollments': student.enrollments.select_related('intake__course'),
        'deposit': deposit,
        'available_credit': available_credit(student),
        'invoices': Invoice.objects.filter(student=student).exclude(
            status__in=('draft', 'cancelled'),
        ).prefetch_related('allocations__payment', 'online_payment_attempts'),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def profile(request):
    student = ensure_student(request.user)
    form = StudentProfileForm(
        request.POST or None,
        request.FILES or None,
        instance=student,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your contact information was updated.')
        return redirect('student:profile')
    return render(request, 'students/profile.html', {
        'student': student,
        'form': form,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def choose_course(request, course_id):
    course = get_object_or_404(Course, pk=course_id, published=True)
    if request.method == 'POST':
        try:
            enrollment = select_course(request.user, course.pk)
        except ValidationError as error:
            messages.error(request, '; '.join(error.messages))
            return redirect('student:dashboard')
        messages.success(request, f'{course.name} has been selected.')
        deposit = DepositInvoice.objects.select_related('invoice').get(student=enrollment.student)
        if deposit.invoice.status != 'paid':
            return redirect('payments:invoice-checkout', deposit.invoice_id)
        return redirect('student:dashboard')
    return render(request, 'students/choose_course.html', {'course': course})


@login_required
@require_POST
def pay_balance(request, enrollment_id):
    enrollment = get_object_or_404(
        CourseEnrollment, pk=enrollment_id, student__user=request.user,
    )
    try:
        invoice = course_balance_invoice(request.user, enrollment.pk)
    except ValidationError as error:
        messages.error(request, '; '.join(error.messages))
        return redirect('student:dashboard')
    if invoice is None:
        messages.success(request, 'Your course is active.')
        return redirect('student:dashboard')
    return redirect('payments:invoice-checkout', invoice.pk)
