"""
Admin interface configuration for admissions models.
"""

from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import RegistrationDraft, Application, Student, Enrollment, WaitingList


@admin.register(RegistrationDraft)
class RegistrationDraftAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'selected_intake', 'completed', 'created_at', 'updated_at')
    list_filter = ('completed', 'created_at')
    search_fields = ('full_name', 'email', 'selected_intake__code')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Registration', {
            'fields': ('user', 'selected_course', 'selected_intake', 'completed')
        }),
        ('Personal Information', {
            'fields': ('full_name', 'email', 'phone', 'whatsapp', 'date_of_birth', 'gender', 'residential_area')
        }),
        ('Educational Background', {
            'fields': ('previous_experience', 'enrollment_reason')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('reference_number', 'user', 'intake', 'status', 'submitted_date')
    list_filter = ('status', 'submitted_date', 'intake')
    search_fields = ('reference_number', 'user__username', 'user__email', 'intake__code')
    readonly_fields = ('reference_number', 'submitted_date', 'created_at', 'updated_at')
    fieldsets = (
        ('Application Details', {
            'fields': ('reference_number', 'user', 'intake', 'status')
        }),
        ('Submission', {
            'fields': ('submitted_date', 'documents')
        }),
        ('Review', {
            'fields': ('reviewer', 'reviewed_date', 'review_notes')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    actions = ['mark_approved', 'mark_rejected', 'mark_pending']

    def mark_approved(self, request, queryset):
        updated = queryset.update(status='approved')
        self.message_user(request, f'{updated} applications marked as approved.')
    mark_approved.short_description = _('Mark selected as approved')

    def mark_rejected(self, request, queryset):
        updated = queryset.update(status='rejected')
        self.message_user(request, f'{updated} applications marked as rejected.')
    mark_rejected.short_description = _('Mark selected as rejected')

    def mark_pending(self, request, queryset):
        updated = queryset.update(status='pending')
        self.message_user(request, f'{updated} applications marked as pending.')
    mark_pending.short_description = _('Mark selected as pending')


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('student_id', 'user', 'enrollment_date')
    list_filter = ('enrollment_date',)
    search_fields = ('student_id', 'user__username', 'user__email')
    readonly_fields = ('student_id', 'enrollment_date', 'created_at', 'updated_at')
    fieldsets = (
        ('Student Information', {
            'fields': ('student_id', 'user', 'enrollment_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def has_add_permission(self, request):
        return False


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'intake', 'status', 'enrollment_date')
    list_filter = ('status', 'enrollment_date', 'intake')
    search_fields = ('student__student_id', 'student__user__username', 'intake__code')
    readonly_fields = ('enrollment_date', 'created_at', 'updated_at')
    fieldsets = (
        ('Enrollment', {
            'fields': ('student', 'intake', 'status')
        }),
        ('Timeline', {
            'fields': ('enrollment_date', 'completion_date')
        }),
        ('Notes', {
            'fields': ('notes',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(WaitingList)
class WaitingListAdmin(admin.ModelAdmin):
    list_display = ('intake', 'student', 'position', 'promoted', 'created_at')
    list_filter = ('promoted', 'intake', 'created_at')
    search_fields = ('intake__code', 'student__student_id', 'student__user__username')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Waiting List Entry', {
            'fields': ('intake', 'student', 'position')
        }),
        ('Status', {
            'fields': ('promoted', 'promotion_date')
        }),
        ('Notes', {
            'fields': ('notes',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
