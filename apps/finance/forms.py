from decimal import Decimal
import re

from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from apps.admissions.models import Student

from .models import Invoice, InvoiceLine, Payment


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ('student', 'description', 'currency', 'due_date')
        widgets = {
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['student'].queryset = Student.objects.select_related('user').order_by(
            'student_id'
        )
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_currency(self):
        currency = self.cleaned_data['currency'].strip().upper()
        if not re.fullmatch(r'[A-Z]{3}', currency):
            raise ValidationError('Enter a three-letter currency code.')
        return currency


class InvoiceLineForm(forms.ModelForm):
    class Meta:
        model = InvoiceLine
        fields = ('description', 'line_type', 'quantity', 'unit_price')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if name == 'line_type' else 'form-control',
            )


InvoiceLineFormSet = inlineformset_factory(
    Invoice,
    InvoiceLine,
    form=InvoiceLineForm,
    extra=1,
    can_delete=True,
)


class ManualPaymentForm(forms.Form):
    METHOD_CHOICES = tuple(
        choice for choice in Payment.METHOD_CHOICES
        if choice[0] not in {'paynow', 'ecocash'}
    )
    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.01'),
    )
    method = forms.ChoiceField(choices=METHOD_CHOICES)
    external_reference = forms.CharField(max_length=120, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control',
            )


class PaymentReversalForm(forms.Form):
    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.01'),
    )
    reason = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_reason(self):
        reason = self.cleaned_data['reason'].strip()
        if not reason:
            raise ValidationError('Provide a reason for the reversal.')
        return reason
