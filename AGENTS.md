# AGENTS.md

## Project Purpose & Scope
Tee-Buddy is a public GitHub demo showcasing **Gemini Nano Banana 3 (`gemini-nano-banana-3`)** and **Gemini Decision 1 (`gemini-decision-1`)** in a fun, real-world t-shirt design flow (`1. Brief → 2. Preview → 3. Refine → 4. Export`).

- **Demo-scoped:** Build strictly what is asked. Skip speculative hardening, production infrastructure, or unrequested edge-case machinery.
- **Pitch before building:** When you spot a worthwhile enhancement, briefly make the case in chat and wait for approval before implementing it.
- **Stateless:** Keep generated artwork in memory/base64; persist nothing to GCS, databases, or server disk.

## Code Documentation for Public Readers
This repo is meant to be read by developers learning Google Gen AI and Nano Banana 3.
- Add concise walkthrough comments at AI/API boundaries explaining *which* model feature is running and *why* (e.g., `"Check the prompt with a cheap decision model to avoid spending image tokens on gibberish"` or `"Upscale finalized ink layers to 2K/4K using Nano Banana 3 direct upscaling"`).
- Leave self-evident code uncommented.

## Context Pointers
- **`DESIGN.md`** — Read before changing UI layout, colors, typography, or Vue component styling (early-2000s American Apparel daylight studio system).
- **`PLAN.md`** — Read before changing Cloud Run deployment, IAM/Secret Manager setup, or Google ADK agent wiring.

## API & Asset Gotchas
- **AI Studio vs. Vertex routing:** Pass `vertexai=False` explicitly on `genai.Client(vertexai=False, api_key=...)` whenever using `GEMINI_API_KEY`; otherwise `GOOGLE_GENAI_USE_VERTEXAI=TRUE` in `.env` routes `/v1beta/decisions` and `/v1beta/interactions` to Vertex AI and returns HTML 404s.
- **`gemini-decision-1` rubric schema:** Pass `score.criteria` as an ordered `list[str]`, never a `dict`.
- **NB3 `task: "upscale"` input rule:** Pass image-only `input` (`[{"type": "image", ...}]`) with `generation_config={"image_config": {"task": "upscale"}}`; adding a text item returns `400 Invalid Argument`. If an upscaled plate returns opaque, restore alpha from the source plate rather than corner flood-filling (which erases white ink).
- **Per-ink recolor isolation:** Only pass `previous_interaction_id` when that ID belongs to the single isolated ink plate (`source in ("single_ink", "nb3_recolor")`); otherwise send the isolated plate PNG in `input`.
- **Mockup luma matte:** `frontend/public/images/shirt-white.png` is an opaque grayscale matte converted to alpha on load inside `ShirtCanvas.vue`.
- **Vue inputs:** Use `:value` + `@input` (never `v-model` together with `:value`) on `<input type="color">`.

## Commands & Workflow
- **Backend syntax check:** `python3 -m py_compile backend/main.py backend/tee_agent/*.py backend/tests/*.py`
- **Backend unit tests (run in dev-machine venv):** `pytest backend/tests/`
- **Frontend build (Node 24 via `fnm`):** `zsh -ic 'cd frontend && npm run build'`
- **Git & secrets:** Never commit `.env` or API keys. Commit and push verified changes to `origin/main` so they can be pulled on the dev machine.
