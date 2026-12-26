# EmotionReco

Multimodal emotion check-in platform built with **Django 4.2**, local **Vision Transformer** facial expression recognition, local **wav2vec2** speech emotion recognition, confidence-weighted multimodal fusion, and an optional **Gemini / Ollama** emotion-aware assistant.

## Features

- **Face check (`/facial/detect/`)**: OpenCV CLAHE + Haar cascade (MTCNN fallback) feeding `trpakov/vit-face-expression` with horizontal-flip TTA and session EMA smoothing. DeepFace fallback if needed.
- **Voice check (`/voice/analyze/`)**: Local `ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition` prosody analysis via `librosa` + `transformers` (no API key required).
- **Joint check-in (`/dashboard/check-in/`)**: Captures a camera frame and 5-second voice clip together, computes the fused mood, and flags whether face and voice agree or diverge.
- **Emotion-aware assistant (`/assistant/`)**: Tone-adapted conversation backed by Gemini (`GEMINI_API_KEY`), Ollama (`OLLAMA_URL`), or a built-in local fallback.
- **Dashboard & alerts (`/dashboard/`)**: 7-day activity chart, emotion distribution, fused mood breakdown, and gentle alerts when heavy moods dominate.
- **Feedback-driven recommendations (`/recommendations/`)**: Cross-DB JSON matching weighted by emotion match, user preferences, personal/global `UserFeedback` ratings, and click-through tracking.
- **REST API v1 & SSE (`/api/v1/`)**:
  - `GET /api/v1/state/`
  - `POST /api/v1/assistant/chat/`
  - `GET /api/v1/recommendations/`
  - `GET /api/v1/history/`
  - `GET /api/v1/stream/events/`
- **Privacy & exports**: CSV export (`/dashboard/export/csv/`, `/admin-panel/export/csv/`), audio/history deletion (`/dashboard/privacy/`), and public pages (`/about/`, `/privacy-policy/`, `/terms/`, `/contact/`, `/health/`).

## Quick Start (Local)

```powershell
cd emotion_recommendation_system
python -m pip install --no-cache-dir -r requirements.txt
Copy-Item .env.example .env
# Edit .env with SECRET_KEY, DB_ENGINE, and optional GEMINI_API_KEY
python manage.py migrate
python generate_recommendations.py
python manage.py createsuperuser
python manage.py runserver
```

> **Windows disk tip:** Set `HF_HOME` to a drive with space (e.g., `$env:HF_HOME = "D:\hf_cache"`) before the first voice/facial request so Hugging Face weights cache there.

## Environment Variables

| Variable | Description |
|---|---|
| `SECRET_KEY` | Strong random Django secret key |
| `DEBUG` | `True` for local dev, `False` for production (enables HTTPS/HSTS/secure cookies) |
| `ALLOWED_HOSTS` | Comma-separated hostnames |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated origins for HTTPS production |
| `DB_ENGINE` | `django.db.backends.sqlite3`, `django.db.backends.postgresql`, or `django.db.backends.mysql` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Database connection details |
| `FACIAL_EMOTION_MODEL` | Defaults to `trpakov/vit-face-expression` |
| `VOICE_EMOTION_MODEL` | Defaults to `ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional Gemini backend for `/assistant/` |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Optional local Ollama backend for `/assistant/` |

## Tests

```powershell
python manage.py test
python manage.py check
```

## Docker Deployment

```bash
docker compose up --build
```
