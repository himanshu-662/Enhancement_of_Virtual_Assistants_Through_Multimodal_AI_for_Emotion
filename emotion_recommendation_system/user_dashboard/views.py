from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.files.storage import default_storage
from django.db.models import Count, Avg
from django.db.models.functions import TruncDate
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from facial_emotion.models import FacialEmotionCapture, FacialEmotionSession
from voice_emotion.models import VoiceEmotionAnalysis
from recommendations.models import UserRecommendation, UserFeedback
from recommendations.recommendation_engine import RecommendationEngine
from recommendations.multimodal_fusion import canonicalize_emotion, fuse_modalities, rank_fused_emotions
from datetime import timedelta
from collections import Counter
import base64
import csv
import json
import logging
import os
import uuid

logger = logging.getLogger(__name__)

@login_required
def user_dashboard(request):
    """Enhanced user dashboard with statistics and charts"""
    user = request.user
    
    # Get recommendation engine & fused mood summary
    fused_scores = {}
    wellness_alert = None
    try:
        engine = RecommendationEngine(user)
        recommendations = engine.get_recommendations(limit=5)
        raw_fused = engine.get_fused_emotion_scores(days=7)
        fused_scores = dict(sorted(raw_fused.items(), key=lambda kv: kv[1], reverse=True))
        negative_weight = sum(raw_fused.get(e, 0.0) for e in ('sad', 'angry', 'fear', 'disgust'))
        if negative_weight >= 0.55 and (
            FacialEmotionCapture.objects.filter(user=user).exists()
            or VoiceEmotionAnalysis.objects.filter(user=user).exists()
        ):
            wellness_alert = {
                'negative_share': round(negative_weight * 100, 1),
                'message': 'Your check-ins over the last week lean heavy. Consider a short pause or chatting with the assistant.',
            }
    except Exception:
        logger.exception("Failed to load recommendations for user %s", user.username)
        recommendations = []
    
    # Get emotion counts
    facial_count = FacialEmotionCapture.objects.filter(user=user).count()
    voice_count = VoiceEmotionAnalysis.objects.filter(user=user).count()
    total_detections = facial_count + voice_count
    
    # Get recent emotions (last 10)
    recent_facial = FacialEmotionCapture.objects.filter(user=user).order_by('-captured_at')[:5]
    recent_voice = VoiceEmotionAnalysis.objects.filter(user=user).order_by('-analyzed_at')[:5]
    
    recent_emotions = []
    for capture in recent_facial:
        recent_emotions.append({
            'type': 'facial',
            'emotion': capture.detected_emotion,
            'confidence': capture.confidence_score,
            'timestamp': capture.captured_at
        })
    
    for analysis in recent_voice:
        recent_emotions.append({
            'type': 'voice',
            'emotion': analysis.detected_emotion,
            'confidence': analysis.confidence_score,
            'timestamp': analysis.analyzed_at
        })
    
    # Sort by timestamp
    recent_emotions = sorted(recent_emotions, key=lambda x: x['timestamp'], reverse=True)[:10]
    
    # Get emotion distribution
    all_facial = list(FacialEmotionCapture.objects.filter(user=user).values_list('detected_emotion', flat=True))
    all_voice = list(VoiceEmotionAnalysis.objects.filter(user=user).values_list('detected_emotion', flat=True))
    all_emotions = all_facial + all_voice
    
    emotion_distribution = dict(Counter(all_emotions))
    dominant_emotion = max(emotion_distribution, key=emotion_distribution.get).title() if emotion_distribution else 'N/A'
    
    # Average confidence
    avg_facial_conf = FacialEmotionCapture.objects.filter(user=user).aggregate(Avg('confidence_score'))['confidence_score__avg'] or 0
    avg_voice_conf = VoiceEmotionAnalysis.objects.filter(user=user).aggregate(Avg('confidence_score'))['confidence_score__avg'] or 0
    avg_confidence = round((avg_facial_conf + avg_voice_conf) / 2, 1) if (avg_facial_conf or avg_voice_conf) else 0
    
    # Last 7 days activity (single grouped query per modality)
    today = timezone.localdate()
    seven_days_ago = timezone.now() - timedelta(days=7)
    facial_by_day = dict(
        FacialEmotionCapture.objects.filter(user=user, captured_at__gte=seven_days_ago)
        .annotate(day=TruncDate('captured_at'))
        .values('day')
        .annotate(c=Count('id'))
        .values_list('day', 'c')
    )
    voice_by_day = dict(
        VoiceEmotionAnalysis.objects.filter(user=user, analyzed_at__gte=seven_days_ago)
        .annotate(day=TruncDate('analyzed_at'))
        .values('day')
        .annotate(c=Count('id'))
        .values_list('day', 'c')
    )
    recent_activity = []
    for i in range(6, -1, -1):
        date = today - timedelta(days=i)
        day_facial = facial_by_day.get(date, 0)
        day_voice = voice_by_day.get(date, 0)
        recent_activity.append({
            'date': date.strftime('%m/%d'),
            'facial': day_facial,
            'voice': day_voice,
            'total': day_facial + day_voice
        })
    
    # Chart data
    emotion_labels = list(emotion_distribution.keys())
    emotion_values = list(emotion_distribution.values())
    
    fused_breakdown = [
        {'emotion': k, 'percent': round(v * 100, 1)}
        for k, v in fused_scores.items()
    ]

    context = {
        'recommendations': recommendations,
        'recent_emotions': recent_emotions,
        'facial_count': facial_count,
        'voice_count': voice_count,
        'total_detections': total_detections,
        'dominant_emotion': dominant_emotion,
        'avg_confidence': avg_confidence,
        'emotion_distribution': emotion_distribution,
        'emotion_labels_json': json.dumps(emotion_labels),
        'emotion_values_json': json.dumps(emotion_values),
        'recent_activity': recent_activity,
        'fused_breakdown': fused_breakdown,
        'wellness_alert': wellness_alert,
    }
    return render(request, 'user_dashboard/dashboard.html', context)

@login_required
def user_emotion_history(request):
    """User's emotion history with filtering"""
    user = request.user
    
    # Get filter parameter
    filter_type = request.GET.get('type', 'all')
    date_filter = request.GET.get('date', 'all')
    
    # Base querysets
    facial_emotions = FacialEmotionCapture.objects.filter(user=user)
    voice_emotions = VoiceEmotionAnalysis.objects.filter(user=user)
    
    # Apply date filter
    now = timezone.now()
    if date_filter == 'today':
        today = timezone.localdate()
        facial_emotions = facial_emotions.filter(captured_at__date=today)
        voice_emotions = voice_emotions.filter(analyzed_at__date=today)
    elif date_filter == 'week':
        week_ago = now - timedelta(days=7)
        facial_emotions = facial_emotions.filter(captured_at__gte=week_ago)
        voice_emotions = voice_emotions.filter(analyzed_at__gte=week_ago)
    elif date_filter == 'month':
        month_ago = now - timedelta(days=30)
        facial_emotions = facial_emotions.filter(captured_at__gte=month_ago)
        voice_emotions = voice_emotions.filter(analyzed_at__gte=month_ago)
    
    # Apply type filter
    if filter_type == 'facial':
        voice_emotions = VoiceEmotionAnalysis.objects.none()
    elif filter_type == 'voice':
        facial_emotions = FacialEmotionCapture.objects.none()
    
    facial_emotions = facial_emotions.order_by('-captured_at')[:50]
    voice_emotions = voice_emotions.order_by('-analyzed_at')[:50]
    
    # Statistics
    total_facial = FacialEmotionCapture.objects.filter(user=user).count()
    total_voice = VoiceEmotionAnalysis.objects.filter(user=user).count()
    
    return render(request, 'user_dashboard/emotions.html', {
        'facial_emotions': facial_emotions,
        'voice_emotions': voice_emotions,
        'filter_type': filter_type,
        'date_filter': date_filter,
        'total_facial': total_facial,
        'total_voice': total_voice,
    })

@login_required
def user_recommendations(request):
    """User's recommendations page"""
    recommendations = UserRecommendation.objects.filter(
        user=request.user
    ).order_by('-recommended_at')[:20]
    
    # Statistics
    total_recommendations = UserRecommendation.objects.filter(user=request.user).count()
    
    return render(request, 'user_dashboard/recommendations.html', {
        'recommendations': recommendations,
        'total_recommendations': total_recommendations,
    })

@login_required
def user_feedback_history(request):
    """User's feedback history"""
    feedbacks = UserFeedback.objects.filter(
        user=request.user
    ).order_by('-created_at')
    
    # Statistics
    total_feedback = feedbacks.count()
    avg_rating = feedbacks.aggregate(Avg('rating'))['rating__avg'] or 0
    
    return render(request, 'user_dashboard/feedback.html', {
        'feedbacks': feedbacks,
        'total_feedback': total_feedback,
        'avg_rating': round(avg_rating, 1),
    })


@login_required
def joint_check_in_view(request):
    """Joint simultaneous Face + Voice multimodal check-in page."""
    return render(request, 'user_dashboard/check_in.html')


@login_required
@require_POST
def joint_check_in_api(request):
    """Analyze a face frame and/or voice clip together and return fused emotion state."""
    import cv2
    import numpy as np
    from facial_emotion.views import _get_detector
    from voice_emotion.views import _get_analyzer, _normalize_predictions, _validate_and_save_audio

    now = timezone.now()
    face_result = None
    voice_result = None
    errors = []

    image_data = request.POST.get('image', '').strip()
    if image_data:
        try:
            encoded = image_data.split(',', 1)[1] if ',' in image_data else image_data
            nparr = np.frombuffer(base64.b64decode(encoded), np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError('Invalid camera image.')
            results = _get_detector().process_frame(frame)
            if results:
                top = results[0]
                emotion = str(top['emotion'])
                conf_pct = round(float(top['confidence']) * 100, 2)
                preds = {k: round(float(v) * 100, 2) for k, v in top['all_predictions'].items()}
                session_id = request.session.get('facial_emotion_session') or str(uuid.uuid4())
                request.session['facial_emotion_session'] = session_id
                session, _ = FacialEmotionSession.objects.get_or_create(
                    session_id=session_id,
                    defaults={'user': request.user},
                )
                FacialEmotionCapture.objects.create(
                    session=session,
                    user=request.user,
                    detected_emotion=emotion,
                    confidence_score=conf_pct,
                    all_predictions=preds,
                )
                face_result = {'emotion': emotion, 'confidence': conf_pct, 'all_predictions': preds}
            else:
                errors.append('No face detected in frame.')
        except Exception as exc:
            logger.exception('Joint check-in facial step failed')
            errors.append(f'Face analysis error: {exc}')

    if 'audio_file' in request.FILES:
        try:
            file_path, full_path = _validate_and_save_audio(request.FILES['audio_file'])
            result = _get_analyzer().analyze_emotion(full_path)
            if result and 'emotion' in result:
                emotion = result['emotion']
                conf_pct = round(float(result.get('confidence', 0.0)) * 100, 2)
                preds = _normalize_predictions(result.get('all_predictions', {}))
                audio_props = result.get('audio_properties', {})
                VoiceEmotionAnalysis.objects.create(
                    user=request.user,
                    audio_file=file_path,
                    detected_emotion=emotion,
                    confidence_score=conf_pct,
                    all_predictions=preds,
                    audio_duration=audio_props.get('duration', 0.0),
                    energy_mean=audio_props.get('energy_mean'),
                )
                voice_result = {'emotion': emotion, 'confidence': conf_pct, 'all_predictions': preds}
            else:
                errors.append('No voice emotion detected.')
        except Exception as exc:
            logger.exception('Joint check-in voice step failed')
            errors.append(f'Voice analysis error: {exc}')

    if not face_result and not voice_result:
        return JsonResponse({
            'success': False,
            'message': ' '.join(errors) or 'Provide a face frame and/or audio recording.',
        }, status=400)

    facial_entries = [(face_result['emotion'], face_result['confidence'], now)] if face_result else []
    voice_entries = [(voice_result['emotion'], voice_result['confidence'], now)] if voice_result else []
    fused = fuse_modalities(facial_entries, voice_entries, now=now)
    top_fused = rank_fused_emotions(fused, top_k=1)[0]

    agreement = 'single_modality'
    agreement_note = 'Only one modality returned a reading.'
    if face_result and voice_result:
        fc = canonicalize_emotion(face_result['emotion'])
        vc = canonicalize_emotion(voice_result['emotion'])
        if fc == vc:
            agreement = 'aligned'
            agreement_note = f"Face and voice agree on {fc}."
        else:
            agreement = 'divergent'
            agreement_note = f"Mixed signal: face reads {fc}, while voice sounds {vc}."

    return JsonResponse({
        'success': True,
        'face': face_result,
        'voice': voice_result,
        'fused_emotion': top_fused,
        'fused_scores': {k: round(v * 100, 1) for k, v in sorted(fused.items(), key=lambda kv: kv[1], reverse=True)},
        'agreement': agreement,
        'agreement_note': agreement_note,
        'warnings': errors,
    })


@login_required
def export_emotions_csv(request):
    """Export the authenticated user's combined facial & voice history as CSV."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{request.user.username}_emotions.csv"'
    writer = csv.writer(response)
    writer.writerow(['type', 'emotion', 'confidence_percent', 'duration_seconds', 'timestamp'])

    for c in FacialEmotionCapture.objects.filter(user=request.user).order_by('-captured_at'):
        writer.writerow(['facial', c.detected_emotion, round(c.confidence_score, 2), '', c.captured_at.isoformat()])
    for a in VoiceEmotionAnalysis.objects.filter(user=request.user).order_by('-analyzed_at'):
        writer.writerow(['voice', a.detected_emotion, round(a.confidence_score, 2), round(a.audio_duration, 2), a.analyzed_at.isoformat()])

    return response


@login_required
def privacy_view(request):
    """Privacy controls: inspect stored data, delete audio files, or clear personal history."""
    from assistant.models import AssistantMessage

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'delete_audio':
            removed = 0
            for analysis in VoiceEmotionAnalysis.objects.filter(user=request.user):
                if analysis.audio_file and analysis.audio_file.name:
                    if default_storage.exists(analysis.audio_file.name):
                        default_storage.delete(analysis.audio_file.name)
                        removed += 1
                    analysis.audio_file = ''
                    analysis.save(update_fields=['audio_file'])
            messages.success(request, f'Removed {removed} saved audio file(s) from disk.')
            return redirect('user_dashboard:privacy')
        elif action == 'clear_history':
            for analysis in VoiceEmotionAnalysis.objects.filter(user=request.user):
                if analysis.audio_file and analysis.audio_file.name and default_storage.exists(analysis.audio_file.name):
                    default_storage.delete(analysis.audio_file.name)
            FacialEmotionCapture.objects.filter(user=request.user).delete()
            FacialEmotionSession.objects.filter(user=request.user).delete()
            VoiceEmotionAnalysis.objects.filter(user=request.user).delete()
            UserRecommendation.objects.filter(user=request.user).delete()
            AssistantMessage.objects.filter(user=request.user).delete()
            messages.success(request, 'All personal emotion logs, audio files, and assistant messages have been deleted.')
            return redirect('user_dashboard:privacy')

    facial_count = FacialEmotionCapture.objects.filter(user=request.user).count()
    voice_count = VoiceEmotionAnalysis.objects.filter(user=request.user).count()
    audio_files_count = VoiceEmotionAnalysis.objects.filter(user=request.user).exclude(audio_file='').count()
    assistant_count = AssistantMessage.objects.filter(user=request.user).count()

    return render(request, 'user_dashboard/privacy.html', {
        'facial_count': facial_count,
        'voice_count': voice_count,
        'audio_files_count': audio_files_count,
        'assistant_count': assistant_count,
    })
