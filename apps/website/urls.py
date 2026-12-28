from django.urls import path
from . import views

app_name = 'website'

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('courses/', views.course_list, name='course-list'),
    path('courses/<slug:slug>/', views.course_detail, name='course-detail'),
    path('contact/', views.contact, name='contact'),
    path('contact/success/', views.contact_success, name='contact-success'),
    path('privacy/', views.content_page, {'slug': 'privacy'}, name='privacy'),
    path('terms/', views.content_page, {'slug': 'terms'}, name='terms'),
]
