"""
Admin interface configuration for website models.
"""

from django.contrib import admin
from .models import (
    Announcement,
    CollegePage,
    ContactSubmission,
    CourseCategory,
    FAQ,
)


@admin.register(CourseCategory)
class CourseCategoryAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('name',)}
    list_display = ('name', 'created_at')
    search_fields = ('name',)
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('title',)}
    list_display = ('title', 'category', 'published', 'featured', 'published_date')
    list_filter = ('category', 'published', 'featured', 'published_date')
    search_fields = ('title', 'body')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        ('Publication', {
            'fields': ('title', 'slug', 'published', 'featured', 'published_date')
        }),
        ('Content', {
            'fields': ('category', 'excerpt', 'body')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(ContactSubmission)
class ContactSubmissionAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'subject', 'created_at', 'responded')
    list_filter = ('responded', 'created_at')
    search_fields = ('name', 'email', 'subject')
    readonly_fields = ('created_at', 'name', 'email', 'phone', 'subject', 'message')
    fieldsets = (
        ('Submission', {
            'fields': ('name', 'email', 'phone', 'subject', 'message', 'created_at')
        }),
        ('Response', {
            'fields': ('responded', 'response_notes')
        }),
    )

    def has_delete_permission(self, request):
        return False


@admin.register(CollegePage)
class CollegePageAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('title',)}
    list_display = ('title', 'slug', 'published', 'updated_at')
    list_filter = ('published',)
    search_fields = ('title', 'body')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ('question', 'position', 'published', 'updated_at')
    list_filter = ('published',)
    search_fields = ('question', 'answer')
    list_editable = ('position', 'published')
    readonly_fields = ('created_at', 'updated_at')
