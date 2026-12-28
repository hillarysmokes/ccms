from django.urls import path

from . import views

app_name = 'payments'

urlpatterns = [
    path('deposit/checkout/', views.deposit_checkout, name='deposit-checkout'),
    path('deposit/start/', views.deposit_start, name='deposit-start'),
    path('paynow/result/', views.paynow_result, name='paynow-result'),
    path(
        'invoices/<int:invoice_id>/checkout/',
        views.invoice_checkout,
        name='invoice-checkout',
    ),
    path(
        'invoices/payment/<uuid:reference>/',
        views.invoice_payment_status,
        name='invoice-payment-status',
    ),
    path(
        'invoices/payment/<uuid:reference>/refresh/',
        views.invoice_payment_refresh,
        name='invoice-payment-refresh',
    ),
    path(
        'ecocash/notify/<uuid:reference>/',
        views.ecocash_notify,
        name='ecocash-notify',
    ),
]
