from django.contrib import admin
from .models import RecommendationItem, UserRecommendation, UserFeedback


@admin.register(RecommendationItem)
class RecommendationItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'popularity_score', 'is_active', 'updated_at')
    search_fields = ('title', 'description')
    list_filter = ('category', 'is_active')


@admin.register(UserRecommendation)
class UserRecommendationAdmin(admin.ModelAdmin):
    list_display = ('user', 'item', 'emotion_context', 'relevance_score', 'viewed', 'clicked', 'recommended_at')
    search_fields = ('user__username', 'item__title', 'emotion_context')
    list_filter = ('emotion_context', 'viewed', 'clicked')


@admin.register(UserFeedback)
class UserFeedbackAdmin(admin.ModelAdmin):
    list_display = ('user', 'recommendation', 'rating', 'feedback_type', 'created_at')
    search_fields = ('user__username', 'comment')
    list_filter = ('rating', 'feedback_type', 'created_at')
