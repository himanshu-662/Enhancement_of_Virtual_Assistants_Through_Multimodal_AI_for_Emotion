"""Emotion-aware virtual assistant reply generator.

Supports optional Gemini API (GEMINI_API_KEY) or local Ollama (OLLAMA_URL),
and falls back cleanly to a deterministic, supportive local response engine
when no external LLM is configured.
"""
import json
import os
import logging
import requests

logger = logging.getLogger(__name__)

TONE_GUIDES = {
    'happy': "Warm, encouraging, and celebratory without being over the top.",
    'sad': "Gentle, empathetic, unhurried, and comforting. Offer small, low-effort steps.",
    'angry': "Calm, grounding, non-judgmental, and concise. Acknowledge frustration first.",
    'fear': "Steady, reassuring, and clear. Focus on one manageable next step.",
    'fearful': "Steady, reassuring, and clear. Focus on one manageable next step.",
    'disgust': "Neutral, respectful, and validating. Help shift focus gently.",
    'surprise': "Curious, calm, and open. Help them process what just happened.",
    'neutral': "Clear, balanced, friendly, and practical.",
    'calm': "Quiet, steady, and supportive.",
}

LOCAL_RESPONSES = {
    'happy': (
        "It sounds like you're in a good place right now. "
        "If you want to make the most of this energy, consider jotting down what's going well or tackling something you've been looking forward to."
    ),
    'sad': (
        "I'm picking up a heavier mood in your recent check-ins, and it's completely okay to take things slowly. "
        "What's one small thing that usually brings you a bit of comfort—a short walk, some quiet music, or talking with someone you trust?"
    ),
    'angry': (
        "It seems like things feel frustrating right now. "
        "If it helps, try taking three slow breaths before responding to whatever triggered this. Want to vent about what happened, or look for a quick way to reset?"
    ),
    'fear': (
        "Things can feel overwhelming when worry builds up. "
        "You don't have to solve everything at once—let's focus on just the next small step. What's weighing on you most right now?"
    ),
    'disgust': (
        "That sounds uncomfortable to sit with. "
        "Taking a brief break or shifting your surroundings for a few minutes can help clear your head. Do you want to talk through what felt off?"
    ),
    'surprise': (
        "That sounds unexpected. Take a moment to let it settle before deciding what to do next—I'm here if you want to talk it through."
    ),
    'neutral': (
        "Your recent check-ins look fairly steady and balanced. "
        "How are you feeling in your own words, and is there anything on your mind you'd like to work through?"
    ),
}


def _call_gemini(user_message, emotion, confidence):
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not api_key:
        return None
    model = os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash')
    tone = TONE_GUIDES.get(emotion, TONE_GUIDES['neutral'])
    prompt = (
        f"You are EmotionReco, a calm, human-sounding virtual assistant. "
        f"The user's recent fused emotion is '{emotion}' (confidence ~{confidence:.0f}%). "
        f"Tone guidance: {tone} "
        f"Keep your reply concise (2-4 sentences), natural, and genuinely supportive.\n\n"
        f"User: {user_message}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = requests.post(
        url,
        params={'key': api_key},
        json={'contents': [{'parts': [{'text': prompt}]}]},
        timeout=12,
    )
    resp.raise_for_status()
    data = resp.json()
    return data['candidates'][0]['content']['parts'][0]['text'].strip()


def _call_ollama(user_message, emotion, confidence):
    ollama_url = os.environ.get('OLLAMA_URL', '').strip()
    if not ollama_url:
        return None
    model = os.environ.get('OLLAMA_MODEL', 'llama3.2')
    tone = TONE_GUIDES.get(emotion, TONE_GUIDES['neutral'])
    system_prompt = (
        f"You are EmotionReco, a calm virtual assistant. "
        f"Recent fused emotion: {emotion} ({confidence:.0f}%). Tone: {tone} "
        f"Reply concisely in 2-4 natural sentences."
    )
    resp = requests.post(
        f"{ollama_url.rstrip('/')}/api/chat",
        json={
            'model': model,
            'stream': False,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_message},
            ],
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()['message']['content'].strip()


def generate_reply(user_message, emotion='neutral', confidence=0.0):
    """Return (reply_text, provider_name) adapted to the user's fused emotion."""
    # Try optional Gemini API first
    try:
        text = _call_gemini(user_message, emotion, confidence)
        if text:
            return text, 'gemini'
    except Exception as exc:
        logger.warning("Gemini request failed (%s), falling back to local.", type(exc).__name__)

    # Try optional local Ollama server
    try:
        text = _call_ollama(user_message, emotion, confidence)
        if text:
            return text, 'ollama'
    except Exception as exc:
        logger.warning("Ollama request failed, falling back: %s", exc)

    # Deterministic, honest local empathetic response
    base = LOCAL_RESPONSES.get(emotion, LOCAL_RESPONSES['neutral'])
    lower_msg = user_message.lower()
    if any(word in lower_msg for word in ('breathe', 'stress', 'anxious', 'overwhelmed', 'panic')):
        base = (
            "Let's slow down for a moment. Try inhaling for 4 seconds, holding for 4, and exhaling for 6. "
            "Repeat that three times, then let's look at just one thing you can handle next."
        )
    elif any(word in lower_msg for word in ('sleep', 'tired', 'exhausted', 'rest')):
        base = (
            "Rest matters more than pushing through exhaustion. "
            "If you can step away from screens for a bit or wrap up early, give yourself permission to recharge."
        )
    elif any(word in lower_msg for word in ('thank', 'thanks', 'appreciate')):
        base = "Anytime. I'm glad to check in with you whenever you want a quick reset."

    return base, 'local'
