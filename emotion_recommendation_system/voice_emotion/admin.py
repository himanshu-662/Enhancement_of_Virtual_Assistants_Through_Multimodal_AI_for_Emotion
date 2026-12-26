from django.contrib import admin
from .models import VoiceEmotionAnalysis


@admin.register(VoiceEmotionAnalysis)
class VoiceEmotionAnalysisAdmin(admin.ModelAdmin):
    list_display = ('user', 'detected_emotion', 'confidence_score', 'audio_duration', 'energy_mean', 'analyzed_at')
    search_fields = ('user__username', 'detected_emotion')
    list_filter = ('detected_emotion', 'analyzed_at')
    readonly_fields = ('analyzed_at',)
