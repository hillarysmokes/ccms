from django import forms

from .ecocash import normalize_ecocash_number
from .models import InvoicePaymentAttempt


class InvoiceCheckoutForm(forms.Form):
    provider = forms.ChoiceField(
        choices=InvoicePaymentAttempt.Provider.choices,
        widget=forms.RadioSelect,
    )
    mobile_number = forms.CharField(
        label='EcoCash mobile number',
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'autocomplete': 'tel',
            'inputmode': 'tel',
            'placeholder': '0771234567',
        }),
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('provider') == InvoicePaymentAttempt.Provider.ECOCASH:
            try:
                cleaned_data['mobile_number'] = normalize_ecocash_number(
                    cleaned_data.get('mobile_number', '')
                )
            except forms.ValidationError as error:
                self.add_error('mobile_number', error)
        return cleaned_data
