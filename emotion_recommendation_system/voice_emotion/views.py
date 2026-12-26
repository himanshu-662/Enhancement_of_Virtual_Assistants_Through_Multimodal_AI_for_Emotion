from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.core.files.storage import default_storage
from django.contrib import messages
from django.conf import settings
from .models import VoiceEmotionAnalysis
import os
import json
import uuid
import traceback


_voice_analyzer = None


def _get_analyzer():
    """Lazily initialize and reuse a single VoiceEmotionAnalyzer instance."""
    global _voice_analyzer
    if _voice_analyzer is None:
        from .analyzer import VoiceEmotionAnalyzer
        _voice_analyzer = VoiceEmotionAnalyzer()
    return _voice_analyzer


def _validate_and_save_audio(audio_file):
    """Validate audio extension and size, then save under a safe UUID filename."""
    ext = os.path.splitext(audio_file.name)[1].lower()
    allowed_exts = getattr(settings, 'ALLOWED_AUDIO_EXTENSIONS', {'.wav', '.mp3', '.m4a', '.ogg', '.webm'})
    max_bytes = getattr(settings, 'MAX_AUDIO_UPLOAD_BYTES', 10 * 1024 * 1024)

    if ext not in allowed_exts:
        raise ValueError(f"Unsupported audio format '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}")
    if audio_file.size > max_bytes:
        raise ValueError(f"Audio file exceeds maximum size of {max_bytes // (1024 * 1024)} MB.")

    safe_name = f"voice_uploads/{uuid.uuid4().hex}{ext}"
    file_path = default_storage.save(safe_name, audio_file)
    return file_path, default_storage.path(file_path)


def _normalize_predictions(all_predictions):
    """Normalize prediction scores to 0-100 percentages."""
    return {k: round(float(v) * 100, 2) if float(v) <= 1.0 else round(float(v), 2) for k, v in all_predictions.items()}


@login_required
def analyze_view(request):
    """Voice emotion analysis page - handles both GET and POST"""

    if request.method == 'POST':
        try:
            if 'audio_file' not in request.FILES:
                messages.error(request, 'No audio file uploaded')
                return redirect('voice_emotion:analyze')

            audio_file = request.FILES['audio_file']
            try:
                file_path, full_path = _validate_and_save_audio(audio_file)
            except ValueError as ve:
                messages.error(request, str(ve))
                return redirect('voice_emotion:analyze')

            try:
                analyzer = _get_analyzer()
                result = analyzer.analyze_emotion(full_path)

                if result and 'emotion' in result:
                    emotion = result['emotion']
                    confidence = result.get('confidence', 0.0) * 100
                    all_predictions = _normalize_predictions(result.get('all_predictions', {}))
                    audio_props = result.get('audio_properties', {})
                else:
                    raise Exception("No emotion detected")

            except Exception as analyzer_error:
                traceback.print_exc()
                messages.error(request, f'Analysis failed: {str(analyzer_error)}')
                return redirect('voice_emotion:analyze')

            try:
                VoiceEmotionAnalysis.objects.create(
                    user=request.user,
                    audio_file=file_path,
                    detected_emotion=emotion,
                    confidence_score=confidence,
                    all_predictions=all_predictions,
                    audio_duration=audio_props.get('duration', 0.0),
                    energy_mean=audio_props.get('energy_mean'),
                )
                messages.success(request, f'Audio analyzed! Emotion: {emotion.upper()} ({confidence:.1f}%)')
                return redirect('voice_emotion:history')

            except Exception as db_error:
                traceback.print_exc()
                messages.error(request, f'Database error: {str(db_error)}')
                return redirect('voice_emotion:analyze')

        except Exception as e:
            traceback.print_exc()
            messages.error(request, f'Error: {str(e)}')
            return redirect('voice_emotion:analyze')

    return render(request, 'voice_emotion/analyze.html')


@login_required
def history_view(request):
    """Voice emotion history page"""
    analyses = VoiceEmotionAnalysis.objects.filter(user=request.user).order_by('-analyzed_at')[:50]
    return render(request, 'voice_emotion/history.html', {'analyses': analyses})


@login_required
def analyze_emotion_api(request):
    """API endpoint for voice emotion analysis (for AJAX/recorded audio)"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'POST method required'}, status=405)

    try:
        if 'audio_file' not in request.FILES:
            return JsonResponse({
                'success': False,
                'message': 'No audio file provided'
            }, status=400)

        audio_file = request.FILES['audio_file']
        try:
            file_path, full_path = _validate_and_save_audio(audio_file)
        except ValueError as ve:
            return JsonResponse({'success': False, 'message': str(ve)}, status=400)

        try:
            analyzer = _get_analyzer()
            result = analyzer.analyze_emotion(full_path)

            if result and 'emotion' in result:
                emotion = result['emotion']
                confidence = result.get('confidence', 0.0) * 100
                all_predictions = _normalize_predictions(result.get('all_predictions', {}))
                audio_props = result.get('audio_properties', {})
            else:
                raise Exception("No emotion detected")

        except Exception as analyzer_error:
            traceback.print_exc()
            return JsonResponse({
                'success': False,
                'message': f'Analysis failed: {str(analyzer_error)}'
            }, status=500)

        VoiceEmotionAnalysis.objects.create(
            user=request.user,
            audio_file=file_path,
            detected_emotion=emotion,
            confidence_score=confidence,
            all_predictions=all_predictions,
            audio_duration=audio_props.get('duration', 0.0),
            energy_mean=audio_props.get('energy_mean'),
        )

        return JsonResponse({
            'success': True,
            'emotion': emotion,
            'confidence': round(confidence, 2),
            'all_predictions': all_predictions
        })

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({
            'success': False,
            'message': f'Server error: {str(e)}'
        }, status=500)
