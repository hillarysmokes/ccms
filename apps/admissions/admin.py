"""
Admin interface configuration for admissions models.
"""

from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse

from .models import (
    Application,
    ApplicationDocument,
    Enrollment,
    RegistrationDraft,
    Student,
    WaitingList,
)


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
            'fields': (
                'full_name',
                'email',
                'phone',
                'whatsapp',
                'date_of_birth',
                'gender',
                'residential_area',
                'address',
                'education_level',
                'emergency_contact_name',
                'emergency_contact_phone',
            )
        }),
        ('Educational Background', {
            'fields': ('previous_experience', 'enrollment_reason')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


class ApplicationDocumentInline(admin.TabularInline):
    model = ApplicationDocument
    fields = ('document_type', 'download_document', 'uploaded_by', 'created_at')
    readonly_fields = fields
    extra = 0
    can_delete = False

    def download_document(self, obj):
        if not obj:
            return '-'
        return format_html(
            '<a href="{}">Download securely</a>',
            reverse('admissions:application-document', args=(obj.pk,)),
        )

    download_document.short_description = 'Document'


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('reference_number', 'user', 'intake', 'status', 'submitted_date')
    list_filter = ('status', 'submitted_date', 'intake')
    search_fields = ('reference_number', 'user__username', 'user__email', 'intake__code')
    readonly_fields = (
        'reference_number',
        'user',
        'course',
        'intake',
        'status',
        'registration_draft',
        'submitted_date',
        'reviewed_by',
        'reviewed_date',
        'rejection_reason',
        'created_at',
        'updated_at',
    )
    fieldsets = (
        ('Application Details', {
            'fields': ('reference_number', 'user', 'course', 'intake', 'status')
        }),
        ('Submission', {
            'fields': ('registration_draft', 'submitted_date')
        }),
        ('Review', {
            'fields': (
                'reviewed_by',
                'reviewed_date',
                'reviewer_notes',
                'rejection_reason',
            )
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    inlines = [ApplicationDocumentInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('student_id', 'user', 'status', 'enrollment_date')
    list_filter = ('status', 'enrollment_date')
    search_fields = ('student_id', 'user__username', 'user__email')
    readonly_fields = (
        'student_id',
        'user',
        'status',
        'active',
        'enrollment_date',
        'created_at',
        'updated_at',
    )
    fieldsets = (
        ('Student Information', {
            'fields': ('student_id', 'user', 'status', 'active', 'enrollment_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'intake', 'status', 'enrollment_date')
    list_filter = ('status', 'enrollment_date', 'intake')
    search_fields = ('student__student_id', 'student__user__username', 'intake__code')
    readonly_fields = (
        'student',
        'intake',
        'status',
        'enrollment_date',
        'completion_date',
        'created_at',
        'updated_at',
    )
    fieldsets = (
        ('Enrollment', {
            'fields': ('student', 'intake', 'status')
        }),
        ('Timeline', {
            'fields': ('enrollment_date', 'completion_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WaitingList)
class WaitingListAdmin(admin.ModelAdmin):
    list_display = ('intake', 'student', 'position', 'promoted', 'created_at')
    list_filter = ('promoted', 'intake', 'created_at')
    search_fields = ('intake__code', 'student__student_id', 'student__user__username')
    readonly_fields = (
        'intake',
        'student',
        'position',
        'promoted',
        'promotion_date',
        'priority_date',
        'created_at',
        'updated_at',
    )
    fieldsets = (
        ('Waiting List Entry', {
            'fields': ('intake', 'student', 'position')
        }),
        ('Status', {
            'fields': ('promoted', 'promotion_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
