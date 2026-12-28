from django.urls import path
from . import views

app_name = 'website'

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('courses/', views.course_list, name='course-list'),
    path('courses/<slug:slug>/', views.course_detail, name='course-detail'),
    path('categories/', views.category_list, name='category-list'),
    path('categories/<slug:slug>/', views.category_detail, name='category-detail'),
    path('intakes/', views.intake_list, name='intake-list'),
    path('admissions/', views.content_page, {'slug': 'admissions'}, name='admissions'),
    path(
        'application-instructions/',
        views.content_page,
        {'slug': 'application-instructions'},
        name='application-instructions',
    ),
    path('announcements/', views.announcement_list, name='announcement-list'),
    path(
        'announcements/<slug:slug>/',
        views.announcement_detail,
        name='announcement-detail',
    ),
    path('faqs/', views.faq_list, name='faq-list'),
    path('contact/', views.contact, name='contact'),
    path('contact/success/', views.contact_success, name='contact-success'),
    path('privacy/', views.content_page, {'slug': 'privacy'}, name='privacy'),
    path('terms/', views.content_page, {'slug': 'terms'}, name='terms'),
]
