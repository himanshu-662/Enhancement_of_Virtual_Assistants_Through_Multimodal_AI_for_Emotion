from .models import RecommendationItem, UserRecommendation, UserFeedback
from .multimodal_fusion import fuse_modalities, rank_fused_emotions
from facial_emotion.models import FacialEmotionCapture
from voice_emotion.models import VoiceEmotionAnalysis
from django.db.models import Q, Count, Avg
from datetime import timedelta
from django.utils import timezone
import random

class RecommendationEngine:
    def __init__(self, user):
        self.user = user
    
    def get_fused_emotion_scores(self, days=7):
        """Return confidence- and recency-weighted fused scores across face and voice."""
        since = timezone.now() - timedelta(days=days)

        facial_entries = list(FacialEmotionCapture.objects.filter(
            user=self.user,
            captured_at__gte=since
        ).values_list('detected_emotion', 'confidence_score', 'captured_at'))

        voice_entries = list(VoiceEmotionAnalysis.objects.filter(
            user=self.user,
            analyzed_at__gte=since
        ).values_list('detected_emotion', 'confidence_score', 'analyzed_at'))

        return fuse_modalities(facial_entries, voice_entries)

    def get_recent_emotions(self, days=7):
        """Get user's top recent emotions using multimodal confidence-weighted fusion."""
        fused_scores = self.get_fused_emotion_scores(days=days)
        return rank_fused_emotions(fused_scores, top_k=3)
    
    def get_recommendations(self, emotion=None, limit=10, save=True):
        """Get personalized recommendations compatible with MySQL, SQLite, and PostgreSQL."""
        if emotion is None:
            recent_emotions = self.get_recent_emotions()
            primary_emotion = recent_emotions[0] if recent_emotions else 'neutral'
        else:
            primary_emotion = emotion
            recent_emotions = [emotion]

        # Avoid PostgreSQL-only __overlap lookup on JSONField.
        # Build OR filter using __contains when supported, with Python fallback for SQLite.
        candidates = list(RecommendationItem.objects.filter(is_active=True).order_by('-popularity_score'))
        target_set = set(recent_emotions) | {primary_emotion}
        matched = [
            item for item in candidates
            if isinstance(item.target_emotions, list) and target_set.intersection(item.target_emotions)
        ]

        # Fall back to top popular active items if no emotion tags match
        pool = matched if matched else candidates
        pool = pool[:limit * 2]

        # Calculate relevance scores
        scored_items = []
        for item in pool:
            relevance = self._calculate_relevance(item, primary_emotion, recent_emotions)
            scored_items.append((item, relevance))

        # Sort by relevance
        scored_items.sort(key=lambda x: x[1], reverse=True)

        # Deduplicate recent UserRecommendation records within the last hour
        recent_cutoff = timezone.now() - timedelta(hours=1)
        final_recommendations = []
        for item, relevance in scored_items[:limit]:
            if save:
                existing = UserRecommendation.objects.filter(
                    user=self.user,
                    item=item,
                    emotion_context=primary_emotion,
                    recommended_at__gte=recent_cutoff,
                ).first()
                if existing:
                    final_recommendations.append(existing)
                else:
                    rec = UserRecommendation.objects.create(
                        user=self.user,
                        item=item,
                        emotion_context=primary_emotion,
                        relevance_score=relevance,
                    )
                    final_recommendations.append(rec)
            else:
                final_recommendations.append(UserRecommendation(
                    user=self.user,
                    item=item,
                    emotion_context=primary_emotion,
                    relevance_score=relevance,
                ))

        return final_recommendations
    
    def _calculate_relevance(self, item, primary_emotion, recent_emotions):
        """Calculate relevance score using emotion match, preferences, feedback, and clicks."""
        score = 0.0

        # Emotion match
        if primary_emotion in item.target_emotions:
            score += 50

        for emotion in recent_emotions:
            if emotion in item.target_emotions:
                score += 20

        # Popularity baseline
        score += item.popularity_score * 2

        # User preferences (if any)
        profile = self.user.profile
        if profile.preferred_categories:
            if item.category in profile.preferred_categories:
                score += 30

        # Feedback-driven learning: personal rating (centered around neutral 3.0)
        user_feedback = UserFeedback.objects.filter(
            user=self.user,
            recommendation__item=item,
        ).aggregate(avg=Avg('rating'), cnt=Count('id'))
        if user_feedback['cnt']:
            score += (user_feedback['avg'] - 3.0) * 12.0

        # Bayesian-smoothed global rating across all users
        global_feedback = UserFeedback.objects.filter(
            recommendation__item=item,
        ).aggregate(avg=Avg('rating'), cnt=Count('id'))
        if global_feedback['cnt']:
            prior_mean, prior_weight = 3.5, 3.0
            smoothed = (
                (global_feedback['avg'] * global_feedback['cnt'] + prior_mean * prior_weight)
                / (global_feedback['cnt'] + prior_weight)
            )
            score += (smoothed - 3.0) * 8.0

        # Click-through engagement boost for this user (capped to avoid echo chambers)
        clicks = UserRecommendation.objects.filter(
            user=self.user,
            item=item,
            clicked=True,
        ).count()
        score += min(clicks * 4.0, 16.0)

        # Small tie-breaking diversity jitter
        score += random.uniform(0, 6)

        return round(score, 2)
