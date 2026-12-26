from django.contrib import admin
from .models import FacialEmotionSession, FacialEmotionCapture


@admin.register(FacialEmotionSession)
class FacialEmotionSessionAdmin(admin.ModelAdmin):
    list_display = ('session_id', 'user', 'start_time', 'end_time', 'duration_seconds')
    search_fields = ('session_id', 'user__username')
    list_filter = ('start_time',)


@admin.register(FacialEmotionCapture)
class FacialEmotionCaptureAdmin(admin.ModelAdmin):
    list_display = ('user', 'detected_emotion', 'confidence_score', 'session', 'captured_at')
    search_fields = ('user__username', 'detected_emotion')
    list_filter = ('detected_emotion', 'captured_at')
    readonly_fields = ('captured_at',)
