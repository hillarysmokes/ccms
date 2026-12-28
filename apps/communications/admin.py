from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'recipient', 'sent_by', 'created_at', 'read_at')
    list_filter = ('created_at', 'read_at')
    search_fields = ('title', 'recipient__username', 'recipient__email')
    readonly_fields = ('created_at', 'updated_at', 'email_sent_at', 'read_at')
