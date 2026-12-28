from django.urls import path
from . import views

app_name = 'staff'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('profiles/', views.profile_list, name='profile-list'),
    path('profiles/new/', views.profile_create, name='profile-create'),
    path('profiles/me/', views.my_profile, name='my-profile'),
    path('profiles/<int:profile_id>/', views.profile_detail, name='profile-detail'),
    path('profiles/<int:profile_id>/edit/', views.profile_edit, name='profile-edit'),
]
