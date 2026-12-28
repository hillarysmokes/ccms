from django.urls import path
from . import views

app_name = 'admissions'

urlpatterns = [
    path('apply/', views.apply, name='apply'),
    path('applications/', views.application_list, name='application-list'),
    path(
        'applications/<str:reference_number>/',
        views.application_detail,
        name='application-detail',
    ),
    path(
        'documents/<int:document_id>/',
        views.application_document,
        name='application-document',
    ),
    path('review/', views.review_queue, name='review-queue'),
]
