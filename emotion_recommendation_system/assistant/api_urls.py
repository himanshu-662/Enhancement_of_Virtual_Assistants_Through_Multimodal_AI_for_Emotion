from django.urls import path
from . import views

app_name = 'api_v1'

urlpatterns = [
    path('state/', views.api_state, name='state'),
    path('recommendations/', views.api_recommendations, name='recommendations'),
    path('history/', views.api_history, name='history'),
    path('assistant/chat/', views.assistant_chat_api, name='assistant_chat'),
    path('stream/events/', views.api_stream_events, name='stream_events'),
]
