from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
import json
import base64
import traceback

from .models import FacialEmotionCapture, FacialEmotionSession

_facial_detector = None


def _get_detector():
    """Lazily initialize and reuse a single FacialEmotionDetector instance."""
    global _facial_detector
    if _facial_detector is None:
        from .emotion_detector import FacialEmotionDetector
        _facial_detector = FacialEmotionDetector()
    return _facial_detector


@login_required
def detect_view(request):
    """Facial emotion detection page"""
    return render(request, 'facial_emotion/detect.html')


@login_required
def detect_emotion_api(request):
    """API endpoint for emotion detection"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'POST method required'}, status=405)
    
    try:
        print("="*50)
        print("EMOTION DETECTION API CALLED")
        print("="*50)
        
        # Get image data
        data = json.loads(request.body)
        image_data = data.get('image')
        
        if not image_data:
            return JsonResponse({'success': False, 'message': 'No image provided'}, status=400)
        
        print(f"Image data length: {len(image_data)}")
        
        # Lazy-import OpenCV/NumPy so slim web-only deployments still boot cleanly
        try:
            import cv2
            import numpy as np
        except ImportError:
            return JsonResponse({
                'success': False,
                'message': 'Local facial ML libraries (opencv/numpy) are not installed in this deployment. Run via Docker or install requirements-ml.txt.'
            }, status=503)

        # Decode image
        image_data = image_data.split(',')[1] if ',' in image_data else image_data
        image_bytes = base64.b64decode(image_data)
        nparr = np.frombuffer(image_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if frame is None:
            return JsonResponse({'success': False, 'message': 'Invalid image data'})
        
        print(f"Image decoded successfully. Shape: {frame.shape}")
        
        # Reuse lazily initialized detector
        detector = _get_detector()
        print("Detector ready")
        
        # Process frame
        results = detector.process_frame(frame)
        print(f"Detection complete. Found {len(results)} face(s)")
        
        if results and len(results) > 0:
            result = results[0]

            # Temporal EMA smoothing over the previous frame in this session
            # to suppress single-frame flicker/blinks.
            raw_preds = {k: float(v) for k, v in result['all_predictions'].items()}
            prev_preds = request.session.get('facial_prev_predictions')
            if isinstance(prev_preds, dict) and prev_preds:
                alpha = 0.65  # 65% current frame, 35% previous smoothed state
                all_labels = set(raw_preds) | set(prev_preds)
                all_predictions = {
                    k: alpha * raw_preds.get(k, 0.0) + (1.0 - alpha) * float(prev_preds.get(k, 0.0))
                    for k in all_labels
                }
            else:
                all_predictions = raw_preds
            request.session['facial_prev_predictions'] = all_predictions

            emotion = max(all_predictions, key=all_predictions.get)
            confidence = float(all_predictions[emotion])
            
            # Save to database
            try:
                from .models import FacialEmotionCapture, FacialEmotionSession
                import uuid
                
                session_id = request.session.get('facial_emotion_session')
                if not session_id:
                    session_id = str(uuid.uuid4())
                    request.session['facial_emotion_session'] = session_id
                    session = FacialEmotionSession.objects.create(
                        user=request.user,
                        session_id=session_id
                    )
                else:
                    session = FacialEmotionSession.objects.filter(
                        session_id=session_id,
                        user=request.user
                    ).first()
                    if not session:
                        session = FacialEmotionSession.objects.create(
                            user=request.user,
                            session_id=session_id
                        )
                
                FacialEmotionCapture.objects.create(
                    session=session,
                    user=request.user,
                    detected_emotion=emotion,
                    confidence_score=confidence * 100,
                    all_predictions=all_predictions
                )
                print("✅ Saved to database successfully")
            except Exception as db_error:
                print(f"⚠️ Database save error: {db_error}")
            
            print(f"✅ Returning result: {emotion} ({confidence*100:.1f}%)")
            
            return JsonResponse({
                'success': True,
                'emotion': emotion,
                'confidence': round(confidence * 100, 2),
                'all_predictions': {k: round(v * 100, 2) for k, v in all_predictions.items()}
            })
        else:
            print("❌ No faces detected")
            return JsonResponse({
                'success': False,
                'message': 'No face detected. Please ensure your face is visible and well-lit.'
            })
            
    except Exception as e:
        print(f"❌ CRITICAL ERROR: {e}")
        traceback.print_exc()
        return JsonResponse({
            'success': False,
            'message': f'Server error: {str(e)}'
        }, status=500)


@login_required
def history_view(request):
    """Facial emotion history page"""
    captures = FacialEmotionCapture.objects.filter(user=request.user).order_by('-captured_at')[:50]
    return render(request, 'facial_emotion/history.html', {'captures': captures})
