# EmotionReco

Multimodal emotion check-in and virtual assistant platform built with **Django 4.2**. It detects emotion locally from **facial expressions** (Vision Transformer) and **vocal tone** (`wav2vec2`), combines both modalities with confidence- and recency-weighted fusion, recommends relevant resources based on user feedback, and provides an emotion-aware conversational assistant.

---

## Architecture

```mermaid
flowchart LR
    Browser["Web Client (Webcam + Mic)"] --> Django["Django 4.2 Application"]
    Django --> Auth["accounts (Profiles & Auth)"]
    Django --> Facial["facial_emotion (OpenCV + ViT)"]
    Django --> Voice["voice_emotion (librosa + wav2vec2)"]
    Django --> Dash["user_dashboard (Joint Check-in, Alerts, Privacy, CSV)"]
    Django --> Recs["recommendations (Multimodal Fusion + Feedback Ranking)"]
    Django --> Assistant["assistant (Chat UI + REST API v1 + SSE)"]
    Django --> Admin["admin_panel (Analytics, Users, Exports)"]

    Facial --> ViT["trpakov/vit-face-expression (local)"]
    Voice --> W2V["ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition (local)"]
    Assistant --> LLM["Gemini / Ollama (optional) or local fallback"]
    Recs --> DB[("SQLite / PostgreSQL / MySQL")]
```

---

## Core Features

| Area | Route | Description |
|---|---|---|
| **Landing & Info** | `/`, `/about/`, `/privacy-policy/`, `/terms/`, `/contact/` | Public product landing page, model overview, plain-English privacy policy, terms, and feedback form. |
| **Face Check** | `/facial/detect/`, `/facial/history/` | CLAHE-enhanced OpenCV Haar cascade (with MTCNN fallback), RGB Vision Transformer (`trpakov/vit-face-expression`) with horizontal-flip TTA, and session EMA smoothing (`0.65 / 0.35`). DeepFace fallback if ViT is unavailable. |
| **Voice Check** | `/voice/analyze/`, `/voice/history/` | Local `wav2vec2` speech emotion recognition from vocal tone and prosody (`16 kHz` mono via `librosa`). Supports browser recording and file upload (`.wav`, `.mp3`, `.m4a`, `.ogg`, `.webm`, max 10 MB). |
| **Joint Check-in** | `/dashboard/check-in/` | Captures a camera frame and 5-second voice clip together, runs both models, computes the fused mood, and reports whether face and voice agree or show a mixed signal. |
| **Dashboard & Alerts** | `/dashboard/` | 7-day activity chart, emotion distribution chart, 7-day fused mood breakdown, and gentle alert when heavy moods (`sad`, `angry`, `fear`, `disgust`) account for ≥ 55% of fused weight. |
| **Assistant** | `/assistant/` | Conversational check-in adapted to the user's fused emotion state. Supports optional Gemini (`GEMINI_API_KEY`) or local Ollama (`OLLAMA_URL`), with a deterministic local fallback. |
| **Recommendations** | `/recommendations/`, `/recommendations/history/` | Cross-database JSON matching weighted by fused emotion, profile preferences, personal/global `UserFeedback` ratings (Bayesian-smoothed), and click-through tracking (`/recommendations/<id>/open/`). |
| **Privacy & Export** | `/dashboard/privacy/`, `/dashboard/export/csv/` | Stored data counts, CSV download, one-click audio file deletion, and full personal history purge. |
| **Admin Panel** | `/admin-panel/`, `/admin-panel/users/`, `/admin-panel/analytics/`, `/admin-panel/emotions/`, `/admin-panel/export/csv/` | Staff-only metrics, user search/filter/sort, 30-day detection trends, feedback review, and system CSV export. |
| **Health Probe** | `/health/` | JSON readiness endpoint verifying database connectivity (`200` / `503`). |

---

## REST API v1 & Live Stream

All `/api/v1/` endpoints require an authenticated session.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/state/` | Returns dominant fused emotion, normalized score breakdown, negative-mood share, and active alert. |
| `POST` | `/api/v1/assistant/chat/` | Accepts `{"message": "..."}` and returns an emotion-adapted reply with provider (`gemini`, `ollama`, or `local`). |
| `GET` | `/api/v1/recommendations/` | Returns ranked personalized recommendations without creating duplicate history rows. |
| `GET` | `/api/v1/history/` | Returns up to 50 recent combined facial and voice check-ins sorted by timestamp. |
| `GET` | `/api/v1/stream/events/` | Server-Sent Events (`text/event-stream`) emitting `emotion_state` snapshots. |

---

## Project Structure

```text
Enhancement_of_Virtual_Assistants_Through_Multimodal_AI_for_Emotion/
├── README.md
├── .gitignore
└── emotion_recommendation_system/
    ├── manage.py
    ├── requirements.txt
    ├── .env.example
    ├── Dockerfile
    ├── docker-compose.yml
    ├── Procfile
    ├── generate_recommendations.py   # Seeds sample RecommendationItem records
    ├── emotion_project/              # Settings, URL routing, public pages, /health/
    ├── accounts/                     # Auth, UserProfile signal, password toggle UX
    ├── facial_emotion/               # Haar/MTCNN + ViT-face-expression detector & API
    ├── voice_emotion/                # Local wav2vec2 analyzer, upload validation & API
    ├── recommendations/              # Multimodal fusion, feedback ranking & click tracking
    ├── user_dashboard/               # Overview, joint check-in, CSV export & privacy controls
    ├── assistant/                    # Emotion-aware chat UI, Gemini/Ollama/local services, API v1
    ├── admin_panel/                  # Staff dashboard, user management, 30-day analytics & CSV
    ├── model_training/               # Offline voice CNN+LSTM training & facial prototype scripts
    ├── static/css/styles.css         # Unified design system
    └── templates/                    # Base layout, landing page, public pages, 403/404/500
```

---

## Local Setup

### Prerequisites
- Python **3.10+** (recommended: `3.10`)
- Modern browser with webcam and microphone access for live check-ins
- Optional: `ffmpeg` for compressed audio uploads (`.mp3`, `.m4a`, `.webm`)

### Installation

```powershell
git clone https://github.com/himanshu-662/Enhancement_of_Virtual_Assistants_Through_Multimodal_AI_for_Emotion.git
cd Enhancement_of_Virtual_Assistants_Through_Multimodal_AI_for_Emotion\emotion_recommendation_system

python -m venv venv
venv\Scripts\activate

python -m pip install --no-cache-dir -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` for local SQLite development:

```env
SECRET_KEY=replace-with-a-strong-random-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

DB_ENGINE=django.db.backends.sqlite3
DB_NAME=db.sqlite3

VOICE_EMOTION_MODEL=ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition
FACIAL_EMOTION_MODEL=trpakov/vit-face-expression

# Optional assistant backends
# GEMINI_API_KEY=your-gemini-api-key
# GEMINI_MODEL=gemini-flash-lite-latest
# OLLAMA_URL=http://127.0.0.1:11434
# OLLAMA_MODEL=llama3.2
```

Initialize the database and start the server:

```powershell
python manage.py migrate
python generate_recommendations.py
python manage.py createsuperuser
python manage.py runserver
```

Visit **http://127.0.0.1:8000/**.

> **Note:** On first use, Hugging Face weights (`trpakov/vit-face-expression` and `ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition`) download automatically and are cached under `HF_HOME` (for example, `C:\hf_cache`).

---

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | Insecure placeholder | Django cryptographic signing key (required in production). |
| `DEBUG` | `True` | Set to `False` in production to enforce HTTPS, HSTS, and secure cookies. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated allowed hostnames. |
| `CSRF_TRUSTED_ORIGINS` | Empty | Comma-separated trusted HTTPS origins in production. |
| `SECURE_SSL_REDIRECT` | `True` (when `DEBUG=False`) | Redirect HTTP requests to HTTPS in production. |
| `SECURE_HSTS_SECONDS` | `31536000` (when `DEBUG=False`) | HTTP Strict Transport Security max-age. |
| `LOG_LEVEL` | `INFO` | Root logger verbosity. |
| `DB_ENGINE` | `django.db.backends.mysql` | Database backend (`sqlite3`, `postgresql`, or `mysql`). |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | `emotion_db1` / `localhost:3307` | Database connection settings. |
| `FACIAL_EMOTION_MODEL` | `trpakov/vit-face-expression` | Hugging Face image-classification model for facial emotion. |
| `VOICE_EMOTION_MODEL` | `ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition` | Hugging Face audio-classification model for voice emotion. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Unset / `gemini-2.5-flash` | Optional Gemini backend for `/assistant/`. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Unset / `llama3.2` | Optional local Ollama backend for `/assistant/`. |

---

## Testing & Verification

```powershell
cd emotion_recommendation_system
python manage.py check
python manage.py test
```

The test suite covers:
- Multimodal label canonicalization, confidence weighting, and exponential recency decay
- Cross-DB recommendation matching, 1-hour deduplication, click tracking, and feedback-driven scoring
- Audio upload extension validation, API auth checks, and label normalization
- Assistant chat API, REST API v1 endpoints, wellness alert logic, CSV exports, and privacy deletion

---

## Deployment

### Docker Compose

```bash
cd emotion_recommendation_system
cp .env.example .env
# Set DEBUG=False, SECRET_KEY, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS, and production DB settings
docker compose up --build -d
```

The container runs `collectstatic` at build time, executes `python manage.py migrate --noinput` on startup, serves with Gunicorn (`2` workers, `120s` timeout), persists Hugging Face cache and uploaded audio in named volumes, and monitors `/health/`.

### PaaS (`Procfile`)
Includes a `release` migration phase and Gunicorn `web` process using `$PORT`.

---

## Security & Privacy Checklist

Before exposing publicly:
1. Set `DEBUG=False` and generate a strong `SECRET_KEY`.
2. Configure `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` for your domain over HTTPS.
3. Use a managed PostgreSQL or MySQL database instead of SQLite.
4. Keep `.env`, `db.sqlite3`, `media/`, and local datasets out of version control (already listed in `.gitignore`).
5. Rotate any API keys immediately if they were ever shared or committed.

---

## Known Limitations

- The emotion classifiers provide automated estimates for wellness/demo purposes and are **not** medical devices.
- Webcam frames are processed in memory and not stored; recorded/uploaded voice clips are stored under `media/voice_uploads/` until removed via `/dashboard/privacy/`.
- The repository includes offline model files in `ml_models/` (`facial_emotion_model.h5`, `voice_emotion_model.h5`, `label_encoder.pkl`) for reference; runtime inference uses the pretrained Hugging Face `ViT` and `wav2vec2` models.

---

## License

MIT
