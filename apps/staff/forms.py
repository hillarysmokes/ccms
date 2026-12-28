from django import forms
from django.contrib.auth.models import User
from django.db.models import Q

from .models import StaffProfile


class StaffProfileForm(forms.ModelForm):
    class Meta:
        model = StaffProfile
        fields = ('user', 'job_title', 'department', 'phone', 'hire_date', 'status')
        widgets = {'hire_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        users = User.objects.filter(is_staff=True).order_by('last_name', 'first_name')
        if self.instance.pk:
            users = users.filter(
                Q(staff_profile__isnull=True) | Q(pk=self.instance.user_id)
            )
        else:
            users = users.exclude(staff_profile__isnull=False)
        self.fields['user'].queryset = users
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                'class',
                'form-select' if isinstance(field.widget, forms.Select) else 'form-control',
            )
