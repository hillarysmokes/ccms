from django.urls import path
from . import views

app_name = 'communications'

urlpatterns = [
    path('', views.inbox, name='inbox'),
    path('sent/', views.sent_list, name='sent-list'),
    path('compose/', views.compose, name='compose'),
    path('<int:notification_id>/read/', views.mark_read, name='mark-read'),
]
