import json
import time
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_GET, require_POST

from recommendations.recommendation_engine import RecommendationEngine
from facial_emotion.models import FacialEmotionCapture
from voice_emotion.models import VoiceEmotionAnalysis
from .models import AssistantMessage
from .services import generate_reply


def _current_emotion_state(user):
    engine = RecommendationEngine(user)
    fused = engine.get_fused_emotion_scores(days=7)
    ranked = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
    dominant, top_score = ranked[0] if ranked else ('neutral', 1.0)
    negative_weight = sum(fused.get(e, 0.0) for e in ('sad', 'angry', 'fear', 'disgust'))
    alert = None
    if negative_weight >= 0.55 and (
        FacialEmotionCapture.objects.filter(user=user).exists()
        or VoiceEmotionAnalysis.objects.filter(user=user).exists()
    ):
        alert = {
            'level': 'gentle',
            'message': 'Your recent check-ins lean heavy. Taking a short break or a quiet walk might help reset.',
            'negative_share': round(negative_weight * 100, 1),
        }
    return {
        'dominant_emotion': dominant,
        'dominant_confidence': round(top_score * 100, 1),
        'fused_scores': {k: round(v * 100, 1) for k, v in ranked},
        'negative_share': round(negative_weight * 100, 1),
        'alert': alert,
    }


@login_required
def assistant_view(request):
    """Conversational emotion-aware virtual assistant page."""
    state = _current_emotion_state(request.user)
    messages_qs = AssistantMessage.objects.filter(user=request.user).order_by('-created_at')[:30]
    chat_history = list(reversed(messages_qs))
    return render(request, 'assistant/chat.html', {
        'state': state,
        'chat_history': chat_history,
    })


@login_required
@require_POST
def assistant_clear_view(request):
    AssistantMessage.objects.filter(user=request.user).delete()
    return redirect('assistant:chat')


@login_required
@require_POST
def assistant_chat_api(request):
    try:
        payload = json.loads(request.body or '{}')
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'message': 'Invalid JSON payload'}, status=400)

    user_message = (payload.get('message') or '').strip()
    if not user_message:
        return JsonResponse({'success': False, 'message': 'Message cannot be empty'}, status=400)

    state = _current_emotion_state(request.user)
    dominant = state['dominant_emotion']
    confidence = state['dominant_confidence']

    AssistantMessage.objects.create(
        user=request.user,
        role='user',
        content=user_message,
        emotion_context=dominant,
        provider='user',
    )

    reply_text, provider = generate_reply(user_message, dominant, confidence)
    reply = AssistantMessage.objects.create(
        user=request.user,
        role='assistant',
        content=reply_text,
        emotion_context=dominant,
        provider=provider,
    )

    return JsonResponse({
        'success': True,
        'reply': reply.content,
        'provider': reply.provider,
        'emotion_context': dominant,
        'confidence': confidence,
        'created_at': reply.created_at.isoformat(),
    })


@login_required
@require_GET
def api_state(request):
    """REST API v1: current fused emotion state and trend alert."""
    return JsonResponse({'success': True, **_current_emotion_state(request.user)})


@login_required
@require_GET
def api_recommendations(request):
    """REST API v1: ranked personalized recommendations."""
    engine = RecommendationEngine(request.user)
    recs = engine.get_recommendations(limit=10, save=False)
    items = [
        {
            'title': r.item.title,
            'description': r.item.description,
            'category': r.item.category,
            'url': r.item.content_url,
            'emotion_context': r.emotion_context,
            'relevance_score': r.relevance_score,
        }
        for r in recs
    ]
    return JsonResponse({'success': True, 'count': len(items), 'recommendations': items})


@login_required
@require_GET
def api_history(request):
    """REST API v1: recent facial and voice check-ins."""
    facial = [
        {
            'type': 'facial',
            'emotion': c.detected_emotion,
            'confidence': round(c.confidence_score, 2),
            'timestamp': c.captured_at.isoformat(),
        }
        for c in FacialEmotionCapture.objects.filter(user=request.user).order_by('-captured_at')[:25]
    ]
    voice = [
        {
            'type': 'voice',
            'emotion': a.detected_emotion,
            'confidence': round(a.confidence_score, 2),
            'duration': round(a.audio_duration, 2),
            'timestamp': a.analyzed_at.isoformat(),
        }
        for a in VoiceEmotionAnalysis.objects.filter(user=request.user).order_by('-analyzed_at')[:25]
    ]
    combined = sorted(facial + voice, key=lambda x: x['timestamp'], reverse=True)[:50]
    return JsonResponse({'success': True, 'count': len(combined), 'history': combined})


@login_required
@require_GET
def api_stream_events(request):
    """Real-time Server-Sent Events (SSE) stream of fused emotion state."""
    user = request.user

    def event_stream():
        # Emit current snapshot immediately plus a short heartbeat cycle
        for _ in range(3):
            data = json.dumps(_current_emotion_state(user))
            yield f"event: emotion_state\ndata: {data}\n\n"
            time.sleep(2)

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response
