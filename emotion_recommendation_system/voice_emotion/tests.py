from django.test import TestCase
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .analyzer import VoiceEmotionAnalyzer
from .views import _validate_and_save_audio


class VoiceEmotionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='bob', password='password123')

    def test_label_normalization(self):
        analyzer = VoiceEmotionAnalyzer()
        self.assertEqual(analyzer._normalize_label('HAP'), 'happy')
        self.assertEqual(analyzer._normalize_label('fear'), 'fearful')
        self.assertEqual(analyzer._normalize_label('surprised'), 'surprise')

    def test_rejects_disallowed_extension(self):
        bad_file = SimpleUploadedFile('malware.exe', b'not-audio', content_type='application/octet-stream')
        with self.assertRaises(ValueError):
            _validate_and_save_audio(bad_file)

    def test_api_requires_auth_and_audio_file(self):
        url = reverse('voice_emotion:analyze_api')
        self.assertEqual(self.client.post(url).status_code, 302)

        self.client.force_login(self.user)
        resp = self.client.post(url)
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()['success'])
