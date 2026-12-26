import os
import logging
import numpy as np
import librosa
from django.conf import settings

logger = logging.getLogger(__name__)

# Normalize common Hugging Face SER label variants to project VOICE_EMOTIONS
LABEL_NORMALIZATION = {
    'ang': 'angry',
    'anger': 'angry',
    'angry': 'angry',
    'cal': 'calm',
    'calm': 'calm',
    'dis': 'disgust',
    'disgust': 'disgust',
    'disgusted': 'disgust',
    'fea': 'fearful',
    'fear': 'fearful',
    'fearful': 'fearful',
    'hap': 'happy',
    'happy': 'happy',
    'happiness': 'happy',
    'neu': 'neutral',
    'neutral': 'neutral',
    'sad': 'sad',
    'sadness': 'sad',
    'sur': 'surprise',
    'surprise': 'surprise',
    'surprised': 'surprise',
}

DEFAULT_MODEL = 'ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition'
TARGET_SAMPLE_RATE = 16000


class VoiceEmotionAnalyzer:
    """Local acoustic speech emotion analyzer powered by Hugging Face wav2vec2."""

    def __init__(self, model_name=None):
        self.model_name = (
            model_name
            or os.environ.get('VOICE_EMOTION_MODEL')
            or getattr(settings, 'VOICE_EMOTION_MODEL', DEFAULT_MODEL)
        )
        self._classifier = None

    def _load_pipeline(self):
        """Lazily load the Hugging Face audio-classification pipeline."""
        if self._classifier is not None:
            return self._classifier

        try:
            from transformers import pipeline
        except ImportError as exc:
            raise RuntimeError(
                "Missing dependencies for local voice emotion analysis. "
                "Install them with: pip install transformers torch"
            ) from exc

        logger.info("Loading local voice emotion model: %s", self.model_name)
        self._classifier = pipeline(
            task='audio-classification',
            model=self.model_name,
            top_k=None,
        )
        return self._classifier

    def _normalize_label(self, raw_label):
        cleaned = str(raw_label).strip().lower()
        return LABEL_NORMALIZATION.get(cleaned, cleaned)

    def analyze_emotion(self, audio_path):
        """Analyze vocal emotion directly from audio prosody using wav2vec2."""
        try:
            if not os.path.exists(audio_path):
                raise FileNotFoundError(f"Audio file not found: {audio_path}")

            audio, sr = librosa.load(audio_path, sr=TARGET_SAMPLE_RATE, mono=True)
            if audio is None or len(audio) == 0:
                raise ValueError("Audio file is empty or unreadable.")

            duration = float(len(audio) / sr)
            rms = librosa.feature.rms(y=audio)[0]
            energy_mean = float(np.mean(rms)) if rms.size else 0.0

            classifier = self._load_pipeline()
            raw_results = classifier(
                {'raw': audio.astype(np.float32), 'sampling_rate': sr}
            )

            if not raw_results:
                return None

            # Merge normalized labels in case model emits synonyms
            predictions = {}
            for entry in raw_results:
                label = self._normalize_label(entry.get('label', 'neutral'))
                score = float(entry.get('score', 0.0))
                predictions[label] = predictions.get(label, 0.0) + score

            dominant_emotion = max(predictions, key=predictions.get)
            confidence = float(predictions[dominant_emotion])

            return {
                'emotion': dominant_emotion,
                'confidence': confidence,
                'all_predictions': predictions,
                'audio_properties': {
                    'duration': round(duration, 2),
                    'energy_mean': round(energy_mean, 6),
                },
            }

        except Exception as exc:
            logger.exception("Voice emotion analysis failed for %s: %s", audio_path, exc)
            raise
