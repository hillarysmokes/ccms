from django import forms

from .models import Assessment, Attendance, Grade


class AttendanceForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ('attendance_date', 'status', 'notes')
        widgets = {'attendance_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control',
            )


class AssessmentForm(forms.ModelForm):
    class Meta:
        model = Assessment
        fields = ('title', 'description', 'due_date', 'maximum_score', 'weight')
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control',
            )


class GradeForm(forms.ModelForm):
    class Meta:
        model = Grade
        fields = ('score', 'feedback')
        widgets = {'feedback': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


class CertificateRevocationForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={'rows': 4}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reason'].widget.attrs.setdefault('class', 'form-control')

    def clean_reason(self):
        reason = self.cleaned_data['reason'].strip()
        if not reason:
            raise forms.ValidationError('Provide a reason for revoking the certificate.')
        return reason
