from django.contrib import admin

from .models import FirstApplicationDeposit, InvoicePaymentAttempt, PaynowAttempt


@admin.register(FirstApplicationDeposit)
class FirstApplicationDepositAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'currency', 'payment', 'needs_review', 'created_at')
    search_fields = ('user__username', 'user__email')
    readonly_fields = ('user', 'amount', 'currency', 'payment', 'application',
                       'needs_review', 'created_at', 'updated_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaynowAttempt)
class PaynowAttemptAdmin(admin.ModelAdmin):
    list_display = ('reference', 'deposit', 'state', 'created_at')
    list_filter = ('state',)
    readonly_fields = ('deposit', 'reference', 'state', 'paynow_reference',
                       'created_at', 'updated_at')
    exclude = ('poll_url', 'checkout_url')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InvoicePaymentAttempt)
class InvoicePaymentAttemptAdmin(admin.ModelAdmin):
    list_display = (
        'reference_code', 'invoice', 'provider', 'amount', 'currency',
        'status', 'late_success', 'created_at',
    )
    list_filter = ('provider', 'status', 'late_success', 'created_at')
    search_fields = (
        'reference_code', 'client_correlator', 'provider_reference',
        'invoice__invoice_number', 'student__student_id',
    )
    readonly_fields = (
        'invoice', 'student', 'provider', 'amount', 'currency',
        'customer_ecocash_number', 'client_correlator', 'reference_code',
        'provider_reference', 'status', 'api_response', 'checkout_url',
        'poll_url', 'last_checked_at', 'late_success', 'payment', 'created_at', 'updated_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
