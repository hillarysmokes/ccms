from django.db import models
from django.utils.translation import gettext_lazy as _


class ReportAccessPermission(models.Model):
    class Meta:
        managed = False
        default_permissions = ()
        permissions = (
            ('view_reports', _('Can view college reports')),
        )
