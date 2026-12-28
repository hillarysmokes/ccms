from django.contrib import admin

from .models import AuditLog, Settings


@admin.register(Settings)
class SettingsAdmin(admin.ModelAdmin):
    fieldsets = (
        ('College information', {
            'fields': (
                'college_name',
                'college_email',
                'college_phone',
                'college_location',
                'college_logo',
                'college_banner',
            )
        }),
        ('Website', {
            'fields': (
                'website_title',
                'website_tagline',
                'website_meta_description',
                'registration_enabled',
                'applications_enabled',
            )
        }),
        ('Paynow public configuration', {
            'fields': (
                'paynow_integration_id',
                'paynow_return_url',
                'paynow_result_url',
                'paynow_currency',
                'paynow_deposit_enabled',
            )
        }),
        ('Metadata', {'fields': ('created_at', 'updated_at')}),
    )
    readonly_fields = ('created_at', 'updated_at')

    def has_add_permission(self, request):
        return not Settings.objects.filter(pk=1).exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.pk = 1
        super().save_model(request, obj, form, change)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'entity_type', 'entity_id')
    list_filter = ('action', 'created_at')
    search_fields = ('entity_type', 'entity_id', 'description')
    readonly_fields = tuple(
        field.name for field in AuditLog._meta.fields
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
