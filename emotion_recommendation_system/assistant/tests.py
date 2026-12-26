import json
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse

from facial_emotion.models import FacialEmotionSession, FacialEmotionCapture
from recommendations.models import RecommendationItem, UserRecommendation, UserFeedback
from recommendations.recommendation_engine import RecommendationEngine
from .models import AssistantMessage


class AdvancedFeaturesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='maya', password='password123')
        self.staff = User.objects.create_user(username='boss', password='password123', is_staff=True)
        self.session = FacialEmotionSession.objects.create(user=self.user, session_id='s-maya')
        FacialEmotionCapture.objects.create(
            session=self.session,
            user=self.user,
            detected_emotion='sad',
            confidence_score=90.0,
        )
        self.item = RecommendationItem.objects.create(
            title='Breathing Space',
            description='Five calm minutes.',
            category='activity',
            content_url='https://example.com/breathe',
            target_emotions=['sad'],
            popularity_score=5.0,
        )

    def test_assistant_chat_and_rest_api(self):
        self.client.force_login(self.user)

        # REST API state reports gentle wellness alert for heavy recent mood
        state_resp = self.client.get(reverse('api_v1:state'))
        self.assertEqual(state_resp.status_code, 200)
        state = state_resp.json()
        self.assertEqual(state['dominant_emotion'], 'sad')
        self.assertIsNotNone(state['alert'])

        # Assistant chat creates user & assistant turns
        chat_resp = self.client.post(
            reverse('assistant:chat_api'),
            data=json.dumps({'message': 'Feeling overwhelmed today'}),
            content_type='application/json',
        )
        self.assertEqual(chat_resp.status_code, 200)
        chat = chat_resp.json()
        self.assertTrue(chat['success'])
        self.assertIn(chat['provider'], ('gemini', 'ollama', 'local'))
        self.assertEqual(AssistantMessage.objects.filter(user=self.user).count(), 2)

        # REST recommendations & history
        recs_resp = self.client.get(reverse('api_v1:recommendations'))
        self.assertEqual(recs_resp.status_code, 200)
        self.assertEqual(recs_resp.json()['count'], 1)

        hist_resp = self.client.get(reverse('api_v1:history'))
        self.assertEqual(hist_resp.status_code, 200)
        self.assertEqual(hist_resp.json()['count'], 1)

    def test_feedback_learning_and_click_tracking(self):
        self.client.force_login(self.user)
        rec = UserRecommendation.objects.create(
            user=self.user,
            item=self.item,
            emotion_context='sad',
            relevance_score=50.0,
        )
        open_resp = self.client.get(reverse('recommendations:open', args=[rec.id]))
        self.assertEqual(open_resp.status_code, 302)
        rec.refresh_from_db()
        self.assertTrue(rec.clicked)
        self.assertTrue(rec.viewed)

        # Rating 5 should boost relevance above rating 1
        engine = RecommendationEngine(self.user)
        low_item = RecommendationItem.objects.create(
            title='Unhelpful Link',
            description='Low rated.',
            category='activity',
            content_url='https://example.com/low',
            target_emotions=['sad'],
            popularity_score=5.0,
        )
        low_rec = UserRecommendation.objects.create(
            user=self.user, item=low_item, emotion_context='sad', relevance_score=50.0
        )
        UserFeedback.objects.create(user=self.user, recommendation=rec, rating=5)
        UserFeedback.objects.create(user=self.user, recommendation=low_rec, rating=1)

        high_score = engine._calculate_relevance(self.item, 'sad', ['sad'])
        low_score = engine._calculate_relevance(low_item, 'sad', ['sad'])
        self.assertGreater(high_score, low_score)

    def test_csv_export_and_privacy_clear(self):
        self.client.force_login(self.user)
        csv_resp = self.client.get(reverse('user_dashboard:export_csv'))
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])
        self.assertIn(b'facial,sad,90.0', csv_resp.content)

        # Admin CSV export requires staff
        self.assertEqual(self.client.get(reverse('admin_panel:export_csv')).status_code, 302)
        self.client.force_login(self.staff)
        admin_csv = self.client.get(reverse('admin_panel:export_csv'))
        self.assertEqual(admin_csv.status_code, 200)
        self.assertIn(b'maya,sad,90.0', admin_csv.content)

        # Clear personal history removes user data
        self.client.force_login(self.user)
        AssistantMessage.objects.create(user=self.user, role='user', content='hi')
        clear_resp = self.client.post(reverse('user_dashboard:privacy'), {'action': 'clear_history'})
        self.assertEqual(clear_resp.status_code, 302)
        self.assertEqual(FacialEmotionCapture.objects.filter(user=self.user).count(), 0)
        self.assertEqual(AssistantMessage.objects.filter(user=self.user).count(), 0)

    def test_joint_check_in_page_and_empty_api(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('user_dashboard:check_in')).status_code, 200)
        resp = self.client.post(reverse('user_dashboard:check_in_api'))
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()['success'])
