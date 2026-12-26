from django.urls import path
from . import views

app_name = 'assistant'

urlpatterns = [
    path('', views.assistant_view, name='chat'),
    path('clear/', views.assistant_clear_view, name='clear'),
    path('api/chat/', views.assistant_chat_api, name='chat_api'),
]
