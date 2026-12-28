from django.contrib import admin

from .models import CourseEnrollment, CourseInvoice, CreditEntry, DepositInvoice


class ReadOnlyAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CourseEnrollment)
class CourseEnrollmentAdmin(ReadOnlyAdmin):
    list_display = ('student', 'course', 'price', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('student__student_id', 'student__user__username', 'course__name')


@admin.register(CreditEntry)
class CreditEntryAdmin(ReadOnlyAdmin):
    list_display = ('student', 'enrollment', 'payment', 'amount', 'created_at')
    search_fields = ('student__student_id', 'payment__reference')


@admin.register(DepositInvoice)
class DepositInvoiceAdmin(ReadOnlyAdmin):
    list_display = ('student', 'invoice', 'created_at')


@admin.register(CourseInvoice)
class CourseInvoiceAdmin(ReadOnlyAdmin):
    list_display = ('enrollment', 'invoice', 'created_at')
