from django import forms
from django.core.exceptions import ValidationError

from .models import ContactSubmission


class ContactForm(forms.ModelForm):
    website = forms.CharField(
        required=False,
        label='',
        widget=forms.TextInput(
            attrs={
                'autocomplete': 'off',
                'tabindex': '-1',
                'class': 'visually-hidden',
                'aria-hidden': 'true',
            }
        ),
    )

    class Meta:
        model = ContactSubmission
        fields = ('name', 'email', 'phone', 'subject', 'message')
        widgets = {
            'message': forms.Textarea(attrs={'rows': 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_website(self):
        return self.cleaned_data.get('website', '')

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('website'):
            raise ValidationError('Unable to accept this submission.')
        return cleaned_data

    def clean_message(self):
        message = self.cleaned_data['message'].strip()
        if not message:
            raise ValidationError('Enter a message.')
        return message
