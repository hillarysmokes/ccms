from io import BytesIO
from decimal import Decimal
from pathlib import Path
from textwrap import wrap

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from apps.payments.models import FirstApplicationDeposit
from apps.payments.paynow import deposit_verified

from .forms import (
    InvoiceForm,
    InvoiceLineFormSet,
    ManualPaymentForm,
    PaymentReversalForm,
)
from .models import Invoice, Payment
from .services import issue_invoice, record_manual_payment, reverse_payment


def _can_manage_finance(user):
    return user.is_active and user.is_superuser


def _can_view_finance(user):
    if not user.is_active:
        return False

    if user.is_superuser:
        return True

    return user.is_staff and (
        user.has_perm('finance.view_invoice')
        or user.groups.filter(
            name__in=(
                'Super Administrator',
                'College Administrator',
                'Finance Officer',
            )
        ).exists()
    )


def _require_finance(user):
    if not _can_view_finance(user):
        raise PermissionDenied


def _require_finance_changes(user, permission):
    if user.is_superuser:
        return
    if not user.is_staff:
        raise PermissionDenied
    if user.groups.filter(
        name__in=('Super Administrator', 'College Administrator', 'Finance Officer')
    ).exists():
        return
    if not user.has_perm(permission):
        raise PermissionDenied


def _register_pdf_fonts():
    import reportlab

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    fonts_dir = Path(reportlab.__file__).parent / 'fonts'
    registered = pdfmetrics.getRegisteredFontNames()
    if 'CCMS Vera' not in registered:
        pdfmetrics.registerFont(TTFont('CCMS Vera', str(fonts_dir / 'Vera.ttf')))
    if 'CCMS Vera Bold' not in registered:
        pdfmetrics.registerFont(TTFont('CCMS Vera Bold', str(fonts_dir / 'VeraBd.ttf')))


@login_required
@require_GET
def dashboard(request):
    _require_finance(request.user)
    invoices = Invoice.objects.exclude(status__in=('draft', 'cancelled'))
    currency_totals = {}
    for invoice in invoices.prefetch_related('lines', 'allocations', 'payment_reversals'):
        totals = currency_totals.setdefault(
            invoice.currency,
            {'collected': Decimal('0.00'), 'outstanding': Decimal('0.00')},
        )
        totals['collected'] += invoice.paid_amount
        totals['outstanding'] += invoice.balance_due
    payments = Payment.objects.filter(status='confirmed')
    return render(request, 'finance/dashboard.html', {
        'invoice_count': invoices.count(),
        'currency_totals': sorted(currency_totals.items()),
        'recent_invoices': invoices.select_related(
            'student',
            'student__user',
        ).order_by('-issued_at')[:8],
        'recent_payments': payments.select_related(
            'recorded_by',
        ).prefetch_related('allocations__invoice')[:8],
    })


@login_required
@require_GET
def invoice_list(request):
    _require_finance(request.user)
    invoices = Invoice.objects.select_related('student', 'student__user')
    status = request.GET.get('status', '').strip()
    query = request.GET.get('q', '').strip()[:100]
    if status in dict(Invoice.STATUS_CHOICES):
        invoices = invoices.filter(status=status)
    if query:
        invoices = invoices.filter(
            Q(invoice_number__icontains=query)
            | Q(student__student_id__icontains=query)
            | Q(student__user__username__icontains=query)
            | Q(student__user__email__icontains=query)
        )
    return render(request, 'finance/invoice_list.html', {
        'page_obj': Paginator(invoices.order_by('-created_at'), 25).get_page(
            request.GET.get('page')
        ),
        'status_choices': Invoice.STATUS_CHOICES,
        'selected_status': status,
        'query': query,
    })


def _save_invoice_form(request, invoice=None):
    form = InvoiceForm(request.POST or None, instance=invoice)
    formset = InvoiceLineFormSet(request.POST or None, instance=invoice)
    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        line_data = [
            item for item in formset.cleaned_data
            if item and not item.get('DELETE') and item.get('description')
        ]
        if not line_data:
            formset.add_error(None, 'Add at least one invoice line.')
            return form, formset, None
        try:
            with transaction.atomic():
                saved_invoice = form.save(commit=False)
                if not saved_invoice.pk:
                    saved_invoice.created_by = request.user
                if saved_invoice.pk:
                    current = Invoice.objects.select_for_update().get(pk=saved_invoice.pk)
                    if current.status != 'draft':
                        raise ValidationError('Only draft invoices can be edited.')
                saved_invoice.save()
                formset.instance = saved_invoice
                formset.save()
        except ValidationError as error:
            form.add_error(None, error)
            return form, formset, None
        return form, formset, saved_invoice
    return form, formset, None


@login_required
@require_http_methods(['GET', 'POST'])
def invoice_create(request):
    _require_finance(request.user)
    _require_finance_changes(request.user, 'finance.add_invoice')
    form, formset, invoice = _save_invoice_form(request)
    if invoice:
        messages.success(request, f'Draft invoice {invoice.invoice_number} created.')
        return redirect('finance:invoice-detail', invoice_id=invoice.pk)
    return render(request, 'finance/invoice_form.html', {
        'form': form,
        'formset': formset,
        'title': 'Create invoice',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def invoice_edit(request, invoice_id):
    _require_finance(request.user)
    _require_finance_changes(request.user, 'finance.change_invoice')
    invoice = get_object_or_404(
        Invoice.objects.prefetch_related('lines'),
        pk=invoice_id,
    )
    if invoice.status != 'draft':
        raise PermissionDenied
    form, formset, saved_invoice = _save_invoice_form(request, invoice)
    if saved_invoice:
        messages.success(request, f'Draft invoice {saved_invoice.invoice_number} updated.')
        return redirect('finance:invoice-detail', invoice_id=saved_invoice.pk)
    return render(request, 'finance/invoice_form.html', {
        'form': form,
        'formset': formset,
        'invoice': invoice,
        'title': 'Edit draft invoice',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def invoice_detail(request, invoice_id):
    _require_finance(request.user)
    invoice = get_object_or_404(
        Invoice.objects.select_related('student', 'student__user', 'created_by')
        .prefetch_related(
            'lines',
            'allocations__payment',
            'payment_reversals__payment',
            'payment_reversals__created_by',
        ),
        pk=invoice_id,
    )
    if request.method == 'POST':
        if request.POST.get('action') != 'issue_invoice':
            messages.error(request, 'Unsupported invoice action.')
            return redirect('finance:invoice-detail', invoice_id=invoice.pk)
        _require_finance_changes(request.user, 'finance.change_invoice')
        try:
            issue_invoice(invoice.pk, request.user)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, 'The invoice was issued.')
        return redirect('finance:invoice-detail', invoice_id=invoice.pk)
    return render(request, 'finance/invoice_detail.html', {
        'invoice': invoice,
        'allocations': invoice.allocations.select_related('payment'),
        'reversals': invoice.payment_reversals.select_related('payment', 'created_by'),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def payment_record(request, invoice_id):
    _require_finance(request.user)
    _require_finance_changes(request.user, 'finance.add_payment')
    invoice = get_object_or_404(Invoice, pk=invoice_id)
    form = ManualPaymentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            payment = record_manual_payment(
                invoice.pk,
                form.cleaned_data['amount'],
                form.cleaned_data['method'],
                request.user,
                form.cleaned_data['external_reference'],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f'Payment {payment.reference} recorded.')
            return redirect('finance:invoice-detail', invoice_id=invoice.pk)
    return render(request, 'finance/payment_form.html', {
        'form': form,
        'invoice': invoice,
        'title': 'Record a payment',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def payment_reverse(request, invoice_id, payment_id):
    _require_finance(request.user)
    _require_finance_changes(request.user, 'finance.add_paymentreversal')
    invoice = get_object_or_404(Invoice, pk=invoice_id)
    payment = get_object_or_404(
        Payment.objects.filter(allocations__invoice=invoice),
        pk=payment_id,
    )
    form = PaymentReversalForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            reverse_payment(
                payment.pk,
                invoice.pk,
                form.cleaned_data['amount'],
                form.cleaned_data['reason'],
                request.user,
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, 'The payment reversal was recorded.')
            return redirect('finance:invoice-detail', invoice_id=invoice.pk)
    return render(request, 'finance/payment_form.html', {
        'form': form,
        'invoice': invoice,
        'payment': payment,
        'title': 'Reverse a payment',
    })


@login_required
@require_GET
def student_invoice_list(request):
    invoices = Invoice.objects.filter(
        student__user=request.user,
    ).exclude(
        status__in=('draft', 'cancelled'),
    ).select_related('student', 'student__user')
    deposit = FirstApplicationDeposit.objects.filter(user=request.user).select_related(
        'payment'
    ).first()
    return render(request, 'finance/student_invoice_list.html', {
        'invoices': invoices,
        'deposit': deposit,
        'deposit_verified': deposit_verified(deposit),
    })


@login_required
@require_GET
def receipt(request, payment_id):
    payment = get_object_or_404(
        Payment.objects.filter(status='confirmed').prefetch_related(
            'allocations__invoice',
            'allocations__invoice__student',
        ),
        pk=payment_id,
    )
    allocations = list(payment.allocations.all())
    if not allocations:
        raise PermissionDenied
    if (
        not _can_manage_finance(request.user)
        and any(allocation.invoice.student.user_id != request.user.pk for allocation in allocations)
    ):
        raise PermissionDenied
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    _register_pdf_fonts()
    document = BytesIO()
    page = canvas.Canvas(document, pagesize=A4)
    page.setTitle(f'Receipt {payment.reference}')
    page.setFont('CCMS Vera Bold', 18)
    page.drawString(54, 785, 'Clyix Computer College')
    page.setFont('CCMS Vera Bold', 13)
    page.drawString(54, 745, 'PAYMENT RECEIPT')
    page.setFont('CCMS Vera', 10)
    page.drawString(54, 720, f'Receipt reference: {payment.reference}')
    paid_at = payment.confirmed_at or payment.created_at
    page.drawString(54, 704, f'Date: {paid_at:%d %B %Y}')
    page.drawString(54, 688, f'Method: {payment.get_method_display()}')
    page.drawString(54, 672, f'Currency: {payment.currency}')
    y = 640
    for allocation in allocations:
        page.drawString(
            54,
            y,
            f'Invoice: {allocation.invoice.invoice_number} '
            f'({allocation.invoice.student.student_id})',
        )
        page.drawRightString(545, y, f'{allocation.invoice.currency} {allocation.amount:,.2f}')
        y -= 22
    page.setFont('CCMS Vera Bold', 11)
    page.drawString(54, y - 10, 'Total received')
    page.drawRightString(545, y - 10, f'{payment.currency} {payment.amount:,.2f}')
    page.setFont('CCMS Vera', 8)
    page.drawString(54, 70, 'This receipt records a confirmed payment in the college ledger.')
    page.save()
    document.seek(0)
    return FileResponse(
        document,
        as_attachment=True,
        filename=f'receipt-{payment.reference}.pdf',
        content_type='application/pdf',
    )


@login_required
@require_GET
def invoice_pdf(request, invoice_id):
    invoice = get_object_or_404(
        Invoice.objects.select_related('student', 'student__user').prefetch_related(
            'lines',
            'allocations__payment',
            'payment_reversals',
        ),
        pk=invoice_id,
    )
    if invoice.status in {'draft', 'cancelled'}:
        raise PermissionDenied
    if (
        not _can_manage_finance(request.user)
        and invoice.student.user_id != request.user.pk
    ):
        raise PermissionDenied
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    _register_pdf_fonts()
    document = BytesIO()
    page = canvas.Canvas(document, pagesize=A4)
    page.setTitle(f'Invoice {invoice.invoice_number}')
    page.setFont('CCMS Vera Bold', 18)
    page.drawString(54, 785, 'Clyix Computer College')
    page.setFont('CCMS Vera Bold', 14)
    page.drawString(54, 745, f'INVOICE {invoice.invoice_number}')
    page.setFont('CCMS Vera', 10)
    page.drawString(54, 720, f'Student: {invoice.student.user.get_full_name()}')
    page.drawString(54, 704, f'Student number: {invoice.student.student_id}')
    issued_at = invoice.issued_at or invoice.created_at
    page.drawString(54, 688, f'Issued: {issued_at:%d %B %Y}')
    page.drawString(54, 672, f'Due: {invoice.due_date:%d %B %Y}')
    page.setFont('CCMS Vera Bold', 9)
    page.drawString(54, 640, 'Description')
    page.drawRightString(420, 640, 'Qty')
    page.drawRightString(490, 640, 'Unit price')
    page.drawRightString(545, 640, 'Amount')
    page.setFont('CCMS Vera', 9)
    y = 620
    for line in invoice.lines.all():
        description_lines = wrap(line.description, width=50) or ['']
        for index, description in enumerate(description_lines):
            if y < 90:
                page.showPage()
                page.setFont('CCMS Vera', 9)
                y = 770
            page.drawString(54, y, description)
            if index == 0:
                page.drawRightString(420, y, f'{line.quantity:g}')
                page.drawRightString(490, y, f'{invoice.currency} {line.unit_price:,.2f}')
                page.drawRightString(545, y, f'{invoice.currency} {line.total_amount:,.2f}')
            y -= 14
        y -= 4
    if y < 125:
        page.showPage()
    page.setFont('CCMS Vera Bold', 10)
    page.drawRightString(545, y - 12, f'Total: {invoice.currency} {invoice.total_amount:,.2f}')
    page.drawRightString(545, y - 30, f'Paid: {invoice.currency} {invoice.paid_amount:,.2f}')
    page.drawRightString(545, y - 48, f'Balance: {invoice.currency} {invoice.balance_due:,.2f}')
    page.setFont('CCMS Vera', 8)
    page.drawString(54, 70, 'Please quote the invoice number when contacting the college about this account.')
    page.save()
    document.seek(0)
    return FileResponse(
        document,
        as_attachment=True,
        filename=f'invoice-{invoice.invoice_number}.pdf',
        content_type='application/pdf',
    )
