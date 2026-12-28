from django.urls import path

from . import views

app_name = 'payments'

urlpatterns = [
    path('deposit/checkout/', views.deposit_checkout, name='deposit-checkout'),
    path('deposit/start/', views.deposit_start, name='deposit-start'),
    path('paynow/result/', views.paynow_result, name='paynow-result'),
]
