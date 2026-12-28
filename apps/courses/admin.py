"""
Admin interface configuration for course models.
"""

from django.contrib import admin
from .models import Instructor, Course, Intake


@admin.register(Instructor)
class InstructorAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'email', 'phone', 'active')
    search_fields = ('first_name', 'last_name', 'email')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Personal Information', {
            'fields': ('first_name', 'last_name', 'email', 'phone')
        }),
        ('Professional', {
            'fields': ('bio', 'avatar', 'active')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'fee', 'published', 'created_at')
    list_filter = ('category', 'published', 'created_at')
    search_fields = ('name', 'description')
    readonly_fields = ('created_at', 'updated_at', 'slug')
    fieldsets = (
        ('Course Information', {
            'fields': ('name', 'slug', 'category')
        }),
        ('Description', {
            'fields': ('short_description', 'description', 'learning_outcomes')
        }),
        ('Pricing & Availability', {
            'fields': ('fee', 'image', 'featured', 'published')
        }),
        ('Details', {
            'fields': ('duration_days', 'training_mode', 'target_audience', 'entry_requirements', 'syllabus'),
            'classes': ('collapse',)
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return request.user.is_superuser
        return (
            request.user.is_superuser
            and not obj.intakes.exists()
            and not obj.applications.exists()
            and not obj.course_orders.exists()
        )

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions


@admin.register(Intake)
class IntakeAdmin(admin.ModelAdmin):
    list_display = ('course', 'code', 'training_mode', 'status', 'start_date', 'max_capacity')
    list_filter = ('status', 'training_mode', 'start_date', 'course')
    search_fields = ('code', 'course__name', 'instructor__last_name')
    readonly_fields = ('created_at', 'updated_at', 'available_spots')
    fieldsets = (
        ('Intake Details', {
            'fields': ('course', 'code', 'training_mode', 'status')
        }),
        ('Schedule', {
            'fields': ('start_date', 'end_date', 'training_days', 'start_time', 'end_time')
        }),
        ('Location & Capacity', {
            'fields': ('venue', 'max_capacity', 'available_spots')
        }),
        ('Instructor', {
            'fields': ('instructor',)
        }),
        ('Applications', {
            'fields': ('application_open_date', 'application_closing_date')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def available_spots(self, obj):
        return obj.available_spots
    available_spots.short_description = 'Available Spots'

    def has_delete_permission(self, request, obj=None):
        return False
