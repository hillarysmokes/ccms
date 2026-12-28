from django.urls import path
from . import views
from . import admin_views

app_name = 'students'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('profile/', views.profile, name='profile'),
    path('courses/<int:course_id>/', views.choose_course, name='choose-course'),
    path('courses/enrollment/<int:enrollment_id>/pay/', views.pay_balance, name='pay-balance'),
    path('manage/', admin_views.dashboard, name='admin-dashboard'),
    path('manage/payments/<uuid:reference>/reconcile/', admin_views.reconcile, name='reconcile'),
]
