"""Confidence- and recency-weighted multimodal emotion fusion.

Combines facial expression captures (DeepFace) and acoustic voice analyses
(wav2vec2) into a single normalized emotion probability distribution.
"""
import math
from django.utils import timezone

# Map modality-specific label names onto a shared emotion space.
CANONICAL_EMOTION_MAP = {
    'fearful': 'fear',
    'fear': 'fear',
    'sadness': 'sad',
    'sad': 'sad',
    'happiness': 'happy',
    'happy': 'happy',
    'anger': 'angry',
    'angry': 'angry',
    'disgusted': 'disgust',
    'disgust': 'disgust',
    'surprised': 'surprise',
    'surprise': 'surprise',
    'calm': 'neutral',
    'neutral': 'neutral',
}


def canonicalize_emotion(label):
    """Normalize an emotion label across facial and voice modalities."""
    if not label:
        return 'neutral'
    return CANONICAL_EMOTION_MAP.get(str(label).strip().lower(), str(label).strip().lower())


def _aggregate_modality(entries, now, half_life_hours=48.0):
    """Aggregate (emotion, confidence_pct, timestamp) rows into a probability dict."""
    scores = {}
    if not entries:
        return scores

    decay_lambda = math.log(2.0) / max(half_life_hours, 1.0)
    for emotion, confidence_pct, timestamp in entries:
        label = canonicalize_emotion(emotion)
        conf = max(0.0, min(1.0, float(confidence_pct or 0.0) / 100.0))
        if timestamp is None:
            age_hours = 0.0
        else:
            age_hours = max(0.0, (now - timestamp).total_seconds() / 3600.0)
        weight = conf * math.exp(-decay_lambda * age_hours)
        scores[label] = scores.get(label, 0.0) + weight

    total = sum(scores.values())
    if total <= 0:
        return {}
    return {k: v / total for k, v in scores.items()}


def fuse_modalities(
    facial_entries,
    voice_entries,
    facial_weight=0.5,
    voice_weight=0.5,
    half_life_hours=48.0,
    now=None,
):
    """Fuse facial and voice emotion records into normalized scores.

    Each entry is a tuple of (detected_emotion, confidence_score_0_to_100, timestamp).
    Returns a dict mapping canonical emotion -> probability (summing to 1.0).
    """
    ref_time = now or timezone.now()
    facial_dist = _aggregate_modality(facial_entries, ref_time, half_life_hours)
    voice_dist = _aggregate_modality(voice_entries, ref_time, half_life_hours)

    if not facial_dist and not voice_dist:
        return {'neutral': 1.0}
    if not voice_dist:
        return facial_dist
    if not facial_dist:
        return voice_dist

    w_sum = facial_weight + voice_weight
    fw = facial_weight / w_sum
    vw = voice_weight / w_sum

    labels = set(facial_dist) | set(voice_dist)
    fused = {
        label: round(fw * facial_dist.get(label, 0.0) + vw * voice_dist.get(label, 0.0), 4)
        for label in labels
    }
    total = sum(fused.values())
    if total <= 0:
        return {'neutral': 1.0}
    return {k: v / total for k, v in fused.items()}


def rank_fused_emotions(fused_scores, top_k=3):
    """Return the top_k emotion labels sorted by fused score descending."""
    return [
        label
        for label, _ in sorted(fused_scores.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
    ]
