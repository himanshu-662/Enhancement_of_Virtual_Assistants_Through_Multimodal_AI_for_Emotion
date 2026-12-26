import os
import logging
import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

DEFAULT_VIT_MODEL = os.environ.get('FACIAL_EMOTION_MODEL', 'trpakov/vit-face-expression')


class FacialEmotionDetector:
    """High-accuracy facial emotion detector.

    Pipeline:
      1. Detect & tightly crop the primary face (OpenCV CLAHE+Haar fast path,
         MTCNN fallback for tilted/low-light faces).
      2. Classify the RGB crop with a modern Vision Transformer
         (`trpakov/vit-face-expression`) using horizontal-flip TTA.
      3. Fall back to DeepFace only if the ViT pipeline is unavailable.
    """

    def __init__(self, model_name=None):
        self.emotion_labels = ['angry', 'disgust', 'fear', 'happy', 'sad', 'surprise', 'neutral']
        self.model_name = model_name or DEFAULT_VIT_MODEL
        self._vit = None
        self._deepface = None
        self._vit_failed = False

        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        self.face_cascade = cv2.CascadeClassifier(cascade_path)
        if self.face_cascade.empty():
            raise RuntimeError("Failed to load OpenCV Haar face cascade classifier.")
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        print(f"Facial emotion detector ready (Haar/MTCNN + {self.model_name} TTA)")

    def _get_vit(self):
        if self._vit is not None:
            return self._vit
        if self._vit_failed:
            return None
        try:
            from transformers import pipeline
            logger.info("Loading local ViT facial emotion model: %s", self.model_name)
            self._vit = pipeline(
                task='image-classification',
                model=self.model_name,
                top_k=None,
            )
            return self._vit
        except Exception as exc:
            self._vit_failed = True
            logger.warning("ViT facial model unavailable (%s), falling back to DeepFace.", type(exc).__name__)
            return None

    def _get_deepface(self):
        if self._deepface is None:
            from deepface import DeepFace
            self._deepface = DeepFace
        return self._deepface

    def _enhance_face_lighting(self, face_roi):
        try:
            lab = cv2.cvtColor(face_roi, cv2.COLOR_BGR2LAB)
            l_chan, a_chan, b_chan = cv2.split(lab)
            merged = cv2.merge((self.clahe.apply(l_chan), a_chan, b_chan))
            return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
        except Exception:
            return face_roi

    def detect_faces(self, frame):
        """Detect faces using CLAHE-enhanced Haar cascade (largest first)."""
        if frame is None or frame.size == 0:
            return []
        try:
            gray = self.clahe.apply(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
            faces = self.face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.08,
                minNeighbors=4,
                minSize=(56, 56),
            )
            if len(faces) == 0:
                return []
            return sorted(faces, key=lambda b: b[2] * b[3], reverse=True)
        except Exception as exc:
            logger.warning("Haar face detection error: %s", exc)
            return []

    def _detect_face_mtcnn(self, frame):
        """Fallback face detector for tilted or dimly lit webcam frames."""
        try:
            from mtcnn import MTCNN
            detector = MTCNN()
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            detections = detector.detect_faces(rgb)
            if not detections:
                return None
            best = max(detections, key=lambda d: d.get('confidence', 0.0) * d['box'][2] * d['box'][3])
            if best.get('confidence', 0.0) < 0.85:
                return None
            x, y, w, h = best['box']
            return max(0, int(x)), max(0, int(y)), int(w), int(h)
        except Exception:
            return None

    def _crop_with_margin(self, frame, x, y, w, h, margin=0.14):
        fh, fw = frame.shape[:2]
        pad_x = int(w * margin)
        pad_y = int(h * margin)
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(fw, x + w + pad_x)
        y2 = min(fh, y + h + pad_y)
        return frame[y1:y2, x1:x2], (x1, y1, x2 - x1, y2 - y1)

    def _predict_vit(self, bgr_crop):
        vit = self._get_vit()
        if vit is None:
            return None
        rgb = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        raw = vit(pil_img)
        return {str(entry['label']).strip().lower(): float(entry['score']) for entry in raw}

    def _predict_deepface(self, bgr_crop):
        df = self._get_deepface()
        result = df.analyze(
            bgr_crop,
            actions=['emotion'],
            enforce_detection=False,
            detector_backend='skip',
            silent=True,
        )
        if isinstance(result, list):
            result = result[0]
        return {str(k).lower(): float(v) / 100.0 for k, v in result['emotion'].items()}

    def predict_emotion(self, face_img):
        """Predict emotion with lighting balance + horizontal-flip TTA."""
        try:
            enhanced = self._enhance_face_lighting(face_img)
            flipped = cv2.flip(enhanced, 1)

            preds_orig = self._predict_vit(enhanced)
            if preds_orig is not None:
                preds_flip = self._predict_vit(flipped) or preds_orig
            else:
                preds_orig = self._predict_deepface(enhanced)
                preds_flip = self._predict_deepface(flipped)

            labels = set(preds_orig) | set(preds_flip)
            avg_preds = {
                label: (preds_orig.get(label, 0.0) + preds_flip.get(label, 0.0)) / 2.0
                for label in labels
            }
            dominant = max(avg_preds, key=avg_preds.get)
            return dominant, float(avg_preds[dominant]), avg_preds
        except Exception as exc:
            logger.exception("Facial emotion prediction error: %s", exc)
            return None, 0.0, {}

    def process_frame(self, frame):
        """Detect the primary face and classify its emotion with ViT + TTA."""
        faces = self.detect_faces(frame)
        box = None
        if len(faces) > 0:
            x, y, w, h = faces[0]
            box = (int(x), int(y), int(w), int(h))
        else:
            box = self._detect_face_mtcnn(frame)

        if box is None:
            return []

        face_roi, (cx, cy, cw, ch) = self._crop_with_margin(frame, *box)
        if face_roi.size == 0:
            return []

        emotion, confidence, all_preds = self.predict_emotion(face_roi)
        if not emotion:
            return []

        return [{
            'emotion': emotion,
            'confidence': confidence,
            'all_predictions': all_preds,
            'coordinates': {'x': int(cx), 'y': int(cy), 'width': int(cw), 'height': int(ch)},
        }]
