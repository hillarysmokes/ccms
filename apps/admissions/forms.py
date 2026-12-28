from pathlib import PurePath

from PIL import Image, UnidentifiedImageError
from django import forms
from django.core.exceptions import ValidationError

from apps.core.validators import MAX_PRIVATE_DOCUMENT_SIZE
from apps.courses.models import Course, Intake

from .models import Application, RegistrationDraft


class ApplicationSubmissionForm(forms.ModelForm):
    supporting_document = forms.FileField(
        required=False,
        help_text='Optional PDF, JPEG or PNG document, up to 10 MB.',
    )

    class Meta:
        model = RegistrationDraft
        fields = (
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
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'address': forms.Textarea(attrs={'rows': 3}),
            'previous_experience': forms.Textarea(attrs={'rows': 3}),
            'enrollment_reason': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control',
            )
        self.fields['selected_course'].queryset = Course.objects.filter(published=True)
        course_id = self.data.get('selected_course') or self.initial.get('selected_course')
        if not course_id and self.instance.pk:
            course_id = self.instance.selected_course_id
        intakes = Intake.objects.filter(course__published=True)
        if course_id:
            intakes = intakes.filter(course_id=course_id)
        self.fields['selected_intake'].queryset = intakes.select_related('course')

    def clean(self):
        cleaned_data = super().clean()
        course = cleaned_data.get('selected_course')
        intake = cleaned_data.get('selected_intake')
        if course and intake and intake.course_id != course.pk:
            self.add_error('selected_intake', 'Choose an intake for the selected course.')
        elif intake and not intake.is_application_open:
            self.add_error(
                'selected_intake',
                'This intake is not currently accepting applications or is full.',
            )
        return cleaned_data

    def clean_supporting_document(self):
        upload = self.cleaned_data.get('supporting_document')
        if not upload:
            return upload
        if upload.size > MAX_PRIVATE_DOCUMENT_SIZE:
            raise ValidationError('Documents must be 10 MB or smaller.')
        extension = PurePath(upload.name).suffix.lower()
        if extension == '.pdf':
            if upload.read(5) != b'%PDF-':
                raise ValidationError('The uploaded file is not a valid PDF.')
        elif extension in {'.jpg', '.jpeg', '.png'}:
            try:
                with Image.open(upload) as image:
                    image.verify()
                    if image.format not in {'JPEG', 'PNG'}:
                        raise ValidationError('Upload a JPEG or PNG image.')
            except (UnidentifiedImageError, OSError) as error:
                raise ValidationError('The uploaded image is invalid.') from error
        else:
            raise ValidationError('Upload a PDF, JPEG or PNG document.')
        upload.seek(0)
        return upload


class ApplicationReviewForm(forms.Form):
    STATUS_CHOICES = (
        ('under_review', 'Under Review'),
        ('awaiting_documents', 'Awaiting Documents'),
        ('accepted', 'Accept'),
        ('rejected', 'Reject'),
        ('waitlisted', 'Waitlist'),
    )

    status = forms.ChoiceField(choices=STATUS_CHOICES)
    reviewer_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 4}))
    rejection_reason = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control',
            )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('status') == 'rejected' and not cleaned_data.get('rejection_reason', '').strip():
            self.add_error('rejection_reason', 'Provide a reason when rejecting an application.')
        return cleaned_data
