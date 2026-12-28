from django.contrib import admin

from .models import ReportAccessPermission


@admin.register(ReportAccessPermission)
class ReportAccessPermissionAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return False
