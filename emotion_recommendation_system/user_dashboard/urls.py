from django.urls import path
from . import views

app_name = 'user_dashboard'

urlpatterns = [
    path('', views.user_dashboard, name='dashboard'),
    path('check-in/', views.joint_check_in_view, name='check_in'),
    path('api/check-in/', views.joint_check_in_api, name='check_in_api'),
    path('emotions/', views.user_emotion_history, name='emotions'),
    path('export/csv/', views.export_emotions_csv, name='export_csv'),
    path('privacy/', views.privacy_view, name='privacy'),
    path('recommendations/', views.user_recommendations, name='user_recommendations'),
    path('feedback/', views.user_feedback_history, name='user_feedback'),
]
