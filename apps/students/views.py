from PIL import Image, UnidentifiedImageError
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.admissions.models import Student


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
    student = _student_for_user(request.user)
    if not student:
        messages.info(request, 'Your student portal will be available after admission.')
        return redirect('admissions:application-list')
    enrollments = student.enrollments.filter(
        status='enrolled'
    ).select_related('intake', 'intake__course', 'intake__instructor')
    return render(request, 'students/dashboard.html', {
        'student': student,
        'enrollments': enrollments,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def profile(request):
    student = _student_for_user(request.user)
    if not student:
        return redirect('admissions:application-list')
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
