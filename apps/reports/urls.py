from django.urls import path
from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('admissions.csv', views.admissions_csv, name='admissions-csv'),
    path('finance.csv', views.finance_csv, name='finance-csv'),
]
