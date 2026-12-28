from django.urls import path
from . import views

app_name = 'finance'

urlpatterns = [
    path('invoices/', views.invoice_list, name='invoice-list'),
    path('student/invoices/', views.student_invoice_list, name='student-invoice-list'),
    path('invoices/<int:invoice_id>/pdf/', views.invoice_pdf, name='invoice-pdf'),
    path('receipts/<int:payment_id>/', views.receipt, name='receipt'),
]
