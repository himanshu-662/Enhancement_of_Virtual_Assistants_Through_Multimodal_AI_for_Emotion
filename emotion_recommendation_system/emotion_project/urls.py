from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from .views import (
    home_view,
    about_view,
    privacy_policy_view,
    terms_view,
    contact_view,
    health_view,
)

urlpatterns = [
    path('', home_view, name='home'),
    path('about/', about_view, name='about'),
    path('privacy-policy/', privacy_policy_view, name='privacy_policy'),
    path('terms/', terms_view, name='terms'),
    path('contact/', contact_view, name='contact'),
    path('health/', health_view, name='health'),
    path('admin/', admin.site.urls),
    path('accounts/', include(('accounts.urls', 'accounts'), namespace='accounts')),
    path('facial/', include(('facial_emotion.urls', 'facial_emotion'), namespace='facial_emotion')),
    path('voice/', include(('voice_emotion.urls', 'voice_emotion'), namespace='voice_emotion')),
    path('recommendations/', include(('recommendations.urls', 'recommendations'), namespace='recommendations')),
    path('admin-panel/', include(('admin_panel.urls', 'admin_panel'), namespace='admin_panel')),
    path('dashboard/', include(('user_dashboard.urls', 'user_dashboard'), namespace='user_dashboard')),
    path('assistant/', include(('assistant.urls', 'assistant'), namespace='assistant')),
    path('api/v1/', include(('assistant.api_urls', 'api_v1'), namespace='api_v1')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
