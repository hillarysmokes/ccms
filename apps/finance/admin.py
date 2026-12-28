from django.contrib import admin

from .models import Invoice, InvoiceLine, Payment, PaymentAllocation, PaymentReversal


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0
    readonly_fields = ('description', 'line_type', 'quantity', 'unit_price')
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        'invoice_number',
        'student',
        'status',
        'due_date',
        'currency',
    )
    list_filter = ('status', 'due_date', 'currency')
    search_fields = (
        'invoice_number',
        'student__student_id',
        'student__user__username',
        'student__user__email',
    )
    readonly_fields = tuple(field.name for field in Invoice._meta.fields)
    inlines = (InvoiceLineInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm('finance.view_invoice')

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('reference', 'method', 'status', 'amount', 'currency', 'created_at')
    list_filter = ('method', 'status', 'currency')
    search_fields = ('reference', 'external_reference')
    readonly_fields = tuple(field.name for field in Payment._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm('finance.view_payment')

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaymentAllocation)
class PaymentAllocationAdmin(admin.ModelAdmin):
    list_display = ('payment', 'invoice', 'amount', 'created_at')
    readonly_fields = tuple(field.name for field in PaymentAllocation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm('finance.view_paymentallocation')

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaymentReversal)
class PaymentReversalAdmin(admin.ModelAdmin):
    list_display = ('payment', 'invoice', 'amount', 'created_by', 'created_at')
    readonly_fields = tuple(field.name for field in PaymentReversal._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.has_perm('finance.view_paymentreversal')

    def has_delete_permission(self, request, obj=None):
        return False
