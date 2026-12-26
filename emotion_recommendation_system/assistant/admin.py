from django.contrib import admin
from .models import AssistantMessage


@admin.register(AssistantMessage)
class AssistantMessageAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'emotion_context', 'provider', 'created_at')
    list_filter = ('role', 'emotion_context', 'provider')
    search_fields = ('user__username', 'content')
