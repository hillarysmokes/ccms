from django.urls import path
from . import views

app_name = 'finance'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('invoices/', views.invoice_list, name='invoice-list'),
    path('invoices/new/', views.invoice_create, name='invoice-create'),
    path('invoices/<int:invoice_id>/', views.invoice_detail, name='invoice-detail'),
    path('invoices/<int:invoice_id>/edit/', views.invoice_edit, name='invoice-edit'),
    path(
        'invoices/<int:invoice_id>/payments/new/',
        views.payment_record,
        name='payment-record',
    ),
    path(
        'invoices/<int:invoice_id>/payments/<int:payment_id>/reverse/',
        views.payment_reverse,
        name='payment-reverse',
    ),
    path('invoices/<int:invoice_id>/pdf/', views.invoice_pdf, name='invoice-pdf'),
    path('student/invoices/', views.student_invoice_list, name='student-invoice-list'),
    path('receipts/<int:payment_id>/', views.receipt, name='receipt'),
]
