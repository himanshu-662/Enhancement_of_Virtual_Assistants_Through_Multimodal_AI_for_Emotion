from django.contrib import admin
from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone_number', 'recommendation_frequency', 'notification_enabled', 'updated_at')
    search_fields = ('user__username', 'user__email', 'phone_number')
    list_filter = ('notification_enabled', 'recommendation_frequency')
