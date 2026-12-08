# Tee-Buddy: AI T-Shirt Design Generator on Google Cloud

A demonstration project for learning how to build, run, and deploy AI-agent-powered web applications on **Google Cloud** using the **Google Agent Development Kit (ADK)**, **Vertex AI Model Garden**, **Cloud Run**, and **Vue.js**.

---

## 1. Architecture Overview (Stateless + Gatekeeper + Browser Compositing)

```text
┌─────────────────────────────────────────────────────────────────────┐
│                        Vue.js 3 Frontend (Vite)                     │
│  • Template Style Picker (Retro 80s, Minimalist, Varsity, etc.)     │
│  • Topic & Shirt Text Input + Validation Feedback Banner            │
│  • HTML5 <canvas> Realistic Shirt Compositor (instant color/fit)    │
│  • 1-Click Downloads: Design-Only RGBA PNG & Composite Shirt PNG    │
└───────────────────────────────┬─────────────────────────────────────┘
                                │ HTTP / JSON (REST)
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                  FastAPI Backend + Google ADK (Python)              │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ Step 1: Decision Gate (prompt_validator_tool)                 │  │
│  │ Model: Gemini Flash-Lite (Structured JSON / Pydantic)         │  │
│  │ • Checks text length, visual detail, printability             │  │
│  │ • Blocks expensive image gen & suggests fixes if weak         │  │
│  └──────────────────────────────┬────────────────────────────────┘  │
│                                 │ (Only if approved)                │
│                                 ▼                                   │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │ Step 2: ADK Design Director Agent (LlmAgent)                  │  │
│  │ Model: gemini-2.5-flash (via Vertex AI)                       │  │
│  │ • Combines template style rules + user topic + shirt text     │  │
│  │ • Calls generate_rgba_design tool -> Model Garden             │  │
│  │   (Nano Banana 3 / configurable IMAGE_MODEL_ID)               │  │
│  │ • Returns transparent RGBA PNG directly (no cloud storage)    │  │
│  └───────────────────────────────────────────────────────────────┘  │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
          ┌─────────────────────┴─────────────────────┐
          ▼                                           ▼
┌──────────────────┐                        ┌──────────────────┐
│    Vertex AI     │                        │    Cloud Run     │
│   Model Garden   │                        │  (Hosting/Scale) │
└──────────────────┘                        └──────────────────┘
```

### Key Architectural Decisions
1. **Zero Cloud Storage (Stateless)**: Nothing is persisted in GCS or a database. The backend returns the transparent RGBA PNG directly in the API response, and the Vue.js frontend provides two instant downloads:
   - **Design Only** (transparent RGBA PNG)
   - **Composite Preview** (rendered in-browser via HTML5 `<canvas>` and exported as PNG)
2. **Two-Tier Pre-Generation Decision Gate (Cost Control)**: Before invoking image generation, inputs pass through:
   - **Tier 1 — Deterministic Python Rules (\$0, instant):** Validates template ID, minimum/maximum topic length & word count, shirt text word/character limits (≤6 words / ≤45 chars), line count, URLs, and generic placeholder phrases.
   - **Tier 2 — Gemini Decision 1 (`gemini-decision-1`) via Decisions API (`client.decisions.create`, `v1beta`, `google-genai>=3.2.0`):** Evaluates semantic closed-set questions (`has_visual_detail`, `fits_apparel_print`, `safe_and_original` as `noul` checks + `prompt_quality` as a `score` rubric) in a single forward pass with **zero output tokens** and calibrated probabilities.
   If rejected at either tier, it short-circuits before image generation and returns actionable issues + suggestions.
3. **Nano Banana 3 Ready + RGBA Browser Compositing**:
   - The image model ID is configurable via `IMAGE_MODEL_ID` in `.env` so we can point directly to **Nano Banana 3** as soon as it is live in Vertex AI Model Garden (and test with `gemini-3.1-flash-image` in the meantime).
   - Requests transparent **RGBA PNG** output so the design can be layered directly onto blank t-shirt photos in the browser. Includes a lightweight **Pillow alpha-check/fallback** in case a model returns a solid background instead of a true alpha channel.
   - Because compositing happens in the browser `<canvas>` (with blend modes, fabric shading overlay, and shirt color switching), switching shirt colors or adjusting placement is **instant and free**.

---

## 2. Required SDKs, ADKs, Libraries & CLIs

### Google Cloud & Local CLIs
| Tool | Purpose |
| :--- | :--- |
| **Google Cloud CLI (`gcloud`)** | Authenticate, manage GCP projects, enable APIs, deploy to Cloud Run |
| **Python 3.11+** | Backend runtime for ADK and FastAPI |
| **Node.js 20+ & npm** | Build toolchain for Vue.js 3 + Vite |
| **Docker** *(optional locally)* | Container testing; Cloud Build can build remotely without local Docker |

### Python Backend SDKs & ADK (`backend/requirements.txt`)
| Package | Purpose |
| :--- | :--- |
| `google-adk` | **Agent Development Kit (ADK)** — `LlmAgent`, tool schemas, session state, `adk web` debugger, Cloud Run deployment |
| `google-genai` | **Unified Google Gen AI SDK** — calls Vertex AI Gemini Flash-Lite (decision gate), Gemini Flash (agent), and Nano Banana 3 (image gen) via `genai.Client(vertexai=True)` |
| `google-cloud-aiplatform` | **Vertex AI SDK** — project/region initialization and optional deployment to Vertex AI Agent Engine |
| `fastapi` | Web API framework exposing `/api/templates`, `/api/validate`, `/api/generate`, and `/health` |
| `uvicorn[standard]` | ASGI server for FastAPI |
| `pydantic` | Strict JSON schema definitions for the Flash-Lite decision gate |
| `pillow` | Alpha-channel verification & fallback background stripping to guarantee valid RGBA PNGs |
| `python-dotenv` | Loads local `.env` configuration (`GOOGLE_CLOUD_PROJECT`, `IMAGE_MODEL_ID`, etc.) |

*(Note: `google-cloud-storage` is no longer needed.)*

### Frontend Dependencies (`frontend/package.json`)
| Package | Purpose |
| :--- | :--- |
| `vue` (v3) | Reactive UI framework (Composition API + `<script setup>`) |
| `vite` & `@vitejs/plugin-vue` | Fast local dev server and production bundler |
| `tailwindcss` *(or scoped CSS)* | Clean studio layout for template gallery, validation feedback, and `<canvas>` shirt compositor |

---

## 3. Step-by-Step Build Plan

### Phase 1: Google Cloud Project & Environment Setup
1. **Create/Select a GCP Project** and link a billing account.
2. **Enable Required APIs**:
   - `aiplatform.googleapis.com` (Vertex AI & Model Garden)
   - `run.googleapis.com` (Cloud Run)
   - `cloudbuild.googleapis.com` (Cloud Build)
   - `artifactregistry.googleapis.com` (Artifact Registry)
3. **Authenticate Locally**:
   - `gcloud auth login`
   - `gcloud auth application-default login`
   - `gcloud config set project <YOUR_PROJECT_ID>`
4. **Verify Model Garden Access**:
   - Confirm access to Gemini Flash / Flash-Lite and **Nano Banana 3** (once released) in Vertex AI Model Garden.

### Phase 2: Project Scaffolding
```text
tee-buddy/
├── PLAN.md
├── .env.example
├── .gitignore
├── Dockerfile                  # Multi-stage: builds Vue dist/ + runs FastAPI/ADK
├── backend/
│   ├── requirements.txt
│   ├── main.py                 # FastAPI app + static serving for Vue build
│   ├── tee_agent/
│   │   ├── __init__.py
│   │   ├── agent.py            # ADK LlmAgent definition + tools
│   │   ├── validator.py        # Flash-Lite structured-output decision gate
│   │   ├── templates.py        # Pre-built t-shirt style templates
│   │   └── image_service.py    # google-genai RGBA image gen + Pillow fallback
│   └── tests/
│       └── test_validator_and_tools.py
└── frontend/
    ├── package.json
    ├── vite.config.js          # Dev proxy /api -> http://localhost:8000
    ├── index.html
    ├── public/
    │   └── shirts/             # Blank t-shirt mockup base images (front-view)
    └── src/
        ├── App.vue
        ├── components/
        │   ├── TemplateSelector.vue
        │   ├── DesignControls.vue
        │   └── ShirtCompositor.vue  # HTML5 <canvas> compositor + dual download
        └── services/
            └── api.js
```

### Phase 3: Build & Test the ADK Agent + Decision Gate (`backend/tee_agent/`)
1. **Pre-Generation Decision Gate (`validator.py`)**:
   - Uses Gemini Flash-Lite (`DECISION_MODEL_ID`, e.g., `gemini-2.5-flash-lite` or `gemini-3.5-flash-lite`) with `response_mime_type="application/json"` and a Pydantic `PromptDecision` schema:
     - `approved: bool`
     - `issues: list[str]` (e.g., *"Shirt text is 14 words; keep under 6 words for clean typography"*, *"Topic lacks visual subject detail"*)
     - `suggested_topic: str | None`
     - `suggested_text: str | None`
   - Runs before image generation so bad prompts never trigger costly image calls.
2. **Pre-Built Style Templates (`templates.py`)**:
   - 5–6 curated styles (*Retro 80s Sunset*, *Minimalist Line Art*, *Vintage Varsity*, *Cyberpunk Neon*, *Japanese Woodblock*, *Distressed Skate*) with explicit art direction, color palettes, and typography rules.
3. **RGBA Design Generator (`image_service.py`)**:
   - Calls `genai.Client(vertexai=True, ...)` using `IMAGE_MODEL_ID` (configured for Nano Banana 3).
   - Requests transparent RGBA PNG output suitable for apparel printing (centered graphic, no background clutter).
   - Runs a quick Pillow check: if the returned image lacks a true alpha channel, strips the uniform background to produce a valid RGBA PNG.
   - Returns base64-encoded PNG bytes directly in memory (no disk/bucket persistence).
4. **ADK Agent (`agent.py`)**:
   - `root_agent = LlmAgent(...)` orchestrating template lookup, prompt validation, and RGBA design generation—inspectable via `adk web`.

### Phase 4: FastAPI Bridge (`backend/main.py`)
- `GET /api/templates` — returns available template styles and shirt color presets.
- `POST /api/validate` — runs the cheap Flash-Lite decision gate on `{ template_id, topic, shirt_text }`.
- `POST /api/generate` — runs the decision gate (unless already validated) + ADK agent, returning `{ approved, validation, design_png_base64, prompt_used }` (returns early with suggestions if rejected).
- `GET /health` — Cloud Run health check.
- Serves compiled `frontend/dist` in production.

### Phase 5: Vue.js 3 Studio & Browser `<canvas>` Compositor (`frontend/`)
1. **Template Selector & Controls**: Style cards, topic input, optional shirt text input, and inline validation feedback (with a *"Use suggested prompt"* button if the decision gate flags an issue).
2. **In-Browser Shirt Compositor (`ShirtCompositor.vue`)**:
   - Renders a high-res blank t-shirt base photo onto an HTML5 `<canvas>`.
   - Layers the transparent RGBA design PNG on top with realistic fabric blending (`globalCompositeOperation` / subtle opacity & shadow) and interactive scale/vertical-offset sliders.
   - Instant shirt color switching (Black, White, Heather Grey, Navy, Forest Green, Cream) with zero backend calls.
   - **Two Download Buttons**:
     - **Download Design Only (`.png`)**: Saves the raw transparent RGBA graphic.
     - **Download Shirt Preview (`.png`)**: Exports the `<canvas>` composite as a single PNG.

### Phase 6: Containerize & Deploy to Google Cloud Run
1. Multi-stage `Dockerfile` (builds Vue `dist/` + runs FastAPI/ADK).
2. Deploy with `gcloud run deploy tee-buddy --source . --region us-central1 ...` with `roles/aiplatform.user` on the Cloud Run service account.

---

## 4. Official Google Developer Resources
- **Google Agent Development Kit (ADK)**: https://google.github.io/adk-docs/
- **Google Gen AI Python SDK (`google-genai`)**: https://googleapis.github.io/python-genai/
- **Structured Outputs with Gemini**: https://cloud.google.com/vertex-ai/generative-ai/docs/multimodal/control-generated-output
- **Vertex AI Model Garden**: https://cloud.google.com/model-garden
- **Cloud Run Python Deployment**: https://cloud.google.com/run/docs/quickstarts/build-and-deploy/deploy-python-service
