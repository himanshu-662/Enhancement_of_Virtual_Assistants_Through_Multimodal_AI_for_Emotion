from datetime import timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from facial_emotion.models import FacialEmotionSession, FacialEmotionCapture
from voice_emotion.models import VoiceEmotionAnalysis
from .models import RecommendationItem, UserRecommendation, UserFeedback
from .multimodal_fusion import canonicalize_emotion, fuse_modalities, rank_fused_emotions
from .recommendation_engine import RecommendationEngine


class MultimodalFusionTests(TestCase):
    def test_canonicalize_labels(self):
        self.assertEqual(canonicalize_emotion('fearful'), 'fear')
        self.assertEqual(canonicalize_emotion('CALM'), 'neutral')
        self.assertEqual(canonicalize_emotion('sadness'), 'sad')
        self.assertEqual(canonicalize_emotion(None), 'neutral')

    def test_empty_inputs_default_to_neutral(self):
        self.assertEqual(fuse_modalities([], []), {'neutral': 1.0})

    def test_confidence_and_recency_weighting(self):
        now = timezone.now()
        old = now - timedelta(days=5)
        facial = [('sad', 90.0, now), ('happy', 40.0, old)]
        voice = [('sad', 80.0, now)]
        fused = fuse_modalities(facial, voice, now=now)
        self.assertAlmostEqual(sum(fused.values()), 1.0, places=3)
        self.assertEqual(rank_fused_emotions(fused, top_k=1), ['sad'])


class RecommendationEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='alice', password='password123')
        self.sad_item = RecommendationItem.objects.create(
            title='Quiet Walk',
            description='Step outside for ten minutes.',
            category='activity',
            content_url='https://example.com/walk',
            target_emotions=['sad', 'fear'],
            popularity_score=8.0,
        )
        self.happy_item = RecommendationItem.objects.create(
            title='Upbeat Playlist',
            description='Good music for energy.',
            category='music',
            content_url='https://example.com/music',
            target_emotions=['happy'],
            popularity_score=9.0,
        )

    def test_matches_fused_emotion_and_deduplicates(self):
        session = FacialEmotionSession.objects.create(user=self.user, session_id='s1')
        FacialEmotionCapture.objects.create(
            session=session,
            user=self.user,
            detected_emotion='sad',
            confidence_score=92.0,
        )
        VoiceEmotionAnalysis.objects.create(
            user=self.user,
            audio_file='voice_uploads/test.wav',
            detected_emotion='fearful',
            confidence_score=85.0,
        )

        engine = RecommendationEngine(self.user)
        first = engine.get_recommendations(limit=2)
        second = engine.get_recommendations(limit=2)

        self.assertTrue(len(first) >= 1)
        self.assertEqual(first[0].item, self.sad_item)
        # Deduplicated within 1 hour
        self.assertEqual(UserRecommendation.objects.filter(user=self.user).count(), len(first))
        self.assertEqual(len(second), len(first))

    def test_feedback_validation_and_fk_link(self):
        self.client.force_login(self.user)
        rec = UserRecommendation.objects.create(
            user=self.user,
            item=self.sad_item,
            emotion_context='sad',
            relevance_score=80.0,
        )
        url = reverse('recommendations:feedback', args=[self.sad_item.id])

        # Invalid rating is rejected
        self.client.post(url, {'rating': '99', 'comment': 'bad'})
        self.assertEqual(UserFeedback.objects.count(), 0)

        # Valid rating links the recommendation FK
        resp = self.client.post(url, {'rating': '5', 'comment': 'Helpful'})
        self.assertEqual(resp.status_code, 302)
        fb = UserFeedback.objects.get()
        self.assertEqual(fb.rating, 5)
        self.assertEqual(fb.recommendation, rec)
