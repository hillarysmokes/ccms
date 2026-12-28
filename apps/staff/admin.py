from django.contrib import admin

from .models import StaffProfile


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('staff_id', 'user', 'job_title', 'department', 'status')
    list_filter = ('status', 'department')
    search_fields = ('staff_id', 'user__username', 'user__first_name', 'user__last_name')
    readonly_fields = ('staff_id', 'created_at', 'updated_at')
