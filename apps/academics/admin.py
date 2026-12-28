from django.contrib import admin

from .models import Assessment, Attendance, Certificate, Grade


@admin.register(Assessment)
class AssessmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'intake', 'due_date', 'maximum_score', 'weight')
    list_filter = ('intake', 'due_date')
    search_fields = ('title', 'intake__code', 'intake__course__name')
    readonly_fields = ('created_by', 'created_at', 'updated_at')


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'attendance_date', 'status', 'marked_by')
    list_filter = ('status', 'attendance_date')
    search_fields = (
        'enrollment__student__student_id',
        'enrollment__student__user__username',
        'enrollment__intake__code',
    )
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ('assessment', 'enrollment', 'score', 'graded_by')
    list_filter = ('assessment__intake',)
    search_fields = (
        'assessment__title',
        'enrollment__student__student_id',
        'enrollment__student__user__username',
    )
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ('certificate_number', 'enrollment', 'issued_by', 'revoked_at')
    search_fields = ('certificate_number', 'enrollment__student__student_id')
    readonly_fields = tuple(field.name for field in Certificate._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm('academics.view_certificate')

    def has_delete_permission(self, request, obj=None):
        return False
