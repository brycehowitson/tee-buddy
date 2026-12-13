# Tee-Buddy

Tee-Buddy is a t-shirt artwork generator built to demo Google's Nano Banana 3 (`gemini-nano-banana-3`) image model in a realistic workflow. You pick a garment color, a print style, and 1 to 3 spot ink colors, then walk through generating a transparent graphic, splitting it into separate ink layers, recoloring individual inks, and upscaling the finished plates for download.

The app is stateless. Generated PNGs stay in browser memory as base64, and shirt compositing runs in the browser on an HTML5 `<canvas>`. Nothing is saved to disk, a database, or cloud storage.

## What this demo covers

The interface walks through four steps, each wired to a specific model call:

1. Brief (`gemini-decision-1` and `gemini-nano-banana-3`)
   Choose a shirt color, a template style, 1 to 3 spot ink colors, and a topic with optional short shirt text. Before spending image tokens, the backend runs basic Python validation rules and then calls `gemini-decision-1` via the `v1beta` Decisions API (zero output tokens) to block vague prompts or oversized text. Approved prompts generate a `1K` transparent RGBA PNG using `response_format.background = "transparent"`, passing the active shirt color to the model as negative space.

2. Preview (HTML5 `<canvas>`)
   The transparent artwork composites onto a layered 2000x2000 t-shirt mockup in the browser using multiply shadows and screen highlights. You can swap shirt colors immediately or zoom in at `1x`, `1.75x`, and `2.5x` before committing to further model calls.

3. Refine (layer separation and per-ink recolor)
   Moving into Refine calls `POST /api/separate-layers`, which asks `gemini-nano-banana-3` via the stateful Interactions API (`previous_interaction_id`) to split multi-ink graphics into individual registered RGBA layers. If the model returns fewer layers than expected, the backend falls back to Pillow spot-color quantization so you can keep going. Once separated, you can hide or show each ink on the shirt, adjust chest placement, or pick a new HEX color and call `POST /api/recolor-layer` to have Nano Banana 3 recolor that single ink plate.

4. Export (direct upscaling)
   When the design looks right, Export runs `POST /api/upscale-layers` using Nano Banana 3 direct upscaling (`generation_config.image_config.task = "upscale"` with image-only input) to bring each visible ink plate up to `2K` (2048px) or `4K` (4096px). From there you can download the composite shirt preview PNG and each upscaled transparent ink PNG separately.

A collapsed `AI Stream` bar sits at the bottom of the screen. Click it at any time to see the exact prompts, model IDs, parameters, decision scores, and latency for each step as it runs.

## Prerequisites

- Python 3.11 or newer
- Node.js 20 or newer (tested with Node 24)
- A Google AI Studio API key or a Google Cloud project with Vertex AI enabled

## API keys and credentials

Start by copying the example environment file at the repo root:

```bash
cp .env.example .env
```

You can authenticate with a Google AI Studio key or with Vertex AI on Google Cloud.

### Option 1: Google AI Studio key (fastest for local use)

1. Generate an API key in [Google AI Studio](https://aistudio.google.com/). Make sure billing is attached to the project backing your key, since `gemini-nano-banana-3` and `gemini-decision-1` on `v1beta` require a paid tier.
2. Add the key to `.env`:

```env
GEMINI_API_KEY=your-ai-studio-api-key
DECISION_MODEL_ID=gemini-decision-1
IMAGE_MODEL_ID=gemini-nano-banana-3
IMAGE_SIZE=1K
IMAGE_NATIVE_RGBA=true
```

When `GEMINI_API_KEY` is set, the backend passes `vertexai=False` explicitly on the `v1beta` Decisions and Interactions clients. That keeps those requests pointed at AI Studio even if `GOOGLE_GENAI_USE_VERTEXAI=TRUE` is also set in `.env`.

### Option 2: Vertex AI on Google Cloud

1. Enable the Vertex AI API (`aiplatform.googleapis.com`) on your Google Cloud project and verify your account has `roles/aiplatform.user`.
2. Log in with Application Default Credentials:

```bash
gcloud auth application-default login
gcloud config set project your-gcp-project-id
```

3. Configure `.env` and leave `GEMINI_API_KEY` empty:

```env
GOOGLE_GENAI_USE_VERTEXAI=TRUE
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_REGION=us-central1
GEMINI_API_KEY=
DECISION_MODEL_ID=gemini-decision-1
AGENT_MODEL_ID=gemini-2.5-flash
IMAGE_MODEL_ID=gemini-nano-banana-3
IMAGE_SIZE=1K
IMAGE_NATIVE_RGBA=true
```

Keep `.env` local; it is listed in `.gitignore`.

## Running locally

Run the FastAPI backend and the Vue dev server in two terminals.

Terminal 1 (backend on `http://localhost:8000`):

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Terminal 2 (frontend on `http://localhost:5173`):

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api` and `/health` requests to port `8000` automatically (configured in `frontend/vite.config.js`).

## Tests and project layout

Run the backend unit tests with the backend virtual environment active:

```bash
pytest backend/tests/
```

Build the frontend for production:

```bash
cd frontend && npm run build
```

You can also inspect the optional Google ADK agent (`tee_buddy_director`) by running `adk web` from inside `backend/`.

Where the main pieces live:

- `backend/main.py`: FastAPI routes (`/api/templates`, `/api/validate`, `/api/generate`, `/api/separate-layers`, `/api/recolor-layer`, `/api/upscale-layers`)
- `backend/tee_agent/validator.py`: deterministic checks and the `gemini-decision-1` prompt gate
- `backend/tee_agent/image_service.py`: Nano Banana 3 transparent generation, layer separation, per-ink recolor, and `2K`/`4K` direct upscaling
- `backend/tee_agent/templates.py`: built-in graphic styles and garment color palette
- `backend/tee_agent/agent.py`: Google ADK agent wrapping the validator and generator tools
- `frontend/src/App.vue`: four-step workflow state and AI Stream console logging
- `frontend/src/components/ShirtCanvas.vue`: layered t-shirt `<canvas>` compositor (converts the grayscale `shirt-white.png` matte to alpha on load)
- `frontend/src/components/AiConsole.vue`: collapsible bottom instruction stream drawer

## Deploying to Cloud Run

Local runs still use your `.env` file. For Cloud Run, `.gcloudignore` and `.dockerignore` keep `.env` out of the build upload, and `GEMINI_API_KEY` comes from Secret Manager instead.

### 1. Store your API key in Secret Manager

Enable Secret Manager, create the `gemini-api-key` secret, and let the Cloud Run runtime service account read it:

```bash
gcloud services enable secretmanager.googleapis.com --project tee-buddy-517103

printf '%s' "your-ai-studio-api-key" | gcloud secrets create gemini-api-key \
  --data-file=- \
  --project tee-buddy-517103

PROJECT_NUMBER=$(gcloud projects describe tee-buddy-517103 --format='value(projectNumber)')

gcloud secrets add-iam-policy-binding gemini-api-key \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor" \
  --project tee-buddy-517103
```

If you plan to run without `GEMINI_API_KEY` and call Vertex AI models directly, grant `roles/aiplatform.user` to that same service account.

### 2. Deploy locked down by default

Deploying with `--no-allow-unauthenticated` keeps anyone off your billing quota until you decide to share the URL:

```bash
gcloud run deploy tee-buddy \
  --source . \
  --project tee-buddy-517103 \
  --region us-central1 \
  --memory 2Gi \
  --cpu 2 \
  --timeout 180 \
  --max-instances 2 \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=tee-buddy-517103,GOOGLE_CLOUD_REGION=us-central1,DECISION_MODEL_ID=gemini-decision-1,IMAGE_MODEL_ID=gemini-nano-banana-3,IMAGE_SIZE=1K,IMAGE_NATIVE_RGBA=true" \
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest" \
  --no-allow-unauthenticated
```

The `2Gi` memory limit gives Pillow enough headroom when aligning upscaled `4K` RGBA plates concurrently.

### 3. Open for yourself or turn public access on for a demo

To view the private Cloud Run service locally through your Google credentials without opening it to the internet:

```bash
gcloud run services proxy tee-buddy --project tee-buddy-517103 --region us-central1
```

Then open `http://localhost:8080`.

If you want to demo the public Cloud Run URL live, turn on unauthenticated access right before the demo and lock it back down right after:

```bash
# Turn public access on before a demo
gcloud run services add-iam-policy-binding tee-buddy \
  --project tee-buddy-517103 \
  --region us-central1 \
  --member="allUsers" \
  --role="roles/run.invoker"

# Turn public access off after the demo
gcloud run services remove-iam-policy-binding tee-buddy \
  --project tee-buddy-517103 \
  --region us-central1 \
  --member="allUsers" \
  --role="roles/run.invoker"
```
