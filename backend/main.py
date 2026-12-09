"""FastAPI web server bridging the Vue.js frontend with Vertex AI & Google ADK."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tee_agent.config import get_settings
from tee_agent.image_service import generate_rgba_design
from tee_agent.templates import SHIRT_COLORS, list_templates
from tee_agent.validator import PromptDecision, evaluate_design_prompt

app = FastAPI(
    title="Tee-Buddy API",
    version="0.1.0",
    description="Stateless AI t-shirt design generator powered by Google Cloud Vertex AI and Google ADK.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class DesignRequest(BaseModel):
    template_id: str = Field(..., description="Selected template style ID.")
    topic: str = Field(..., description="Visual description of the shirt artwork.")
    shirt_text: str = Field(default="", description="Optional short text to render on the shirt.")
    art_direction_notes: str = Field(default="", description="Optional extra art direction.")
    image_size: str = Field(default="", description="Optional output resolution: 1K, 2K, or 4K.")
    shirt_color_name: str = Field(default="", description="Target garment color name (for negative-space contrast).")
    shirt_color_hex: str = Field(default="", description="Target garment color hex (e.g., #18181b).")
    max_ink_colors: int = Field(default=0, ge=0, le=3, description="0 for full color, or 1-3 for spot ink color limit.")
    ink_colors: list[str] = Field(default_factory=list, description="Selected spot ink hex colors when limiting inks.")


class GenerateResponse(BaseModel):
    approved: bool
    validation: PromptDecision
    design_png_base64: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    native_rgba_used: Optional[bool] = None
    model_used: Optional[str] = None
    prompt_used: Optional[str] = None


@app.get("/health")
def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "healthy",
        "project_id": settings.project_id,
        "region": settings.region,
        "models": {
            "decision": settings.decision_model_id,
            "agent": settings.agent_model_id,
            "image": settings.image_model_id,
            "image_size": settings.image_size,
            "native_rgba": settings.image_native_rgba,
        },
    }


@app.get("/api/templates")
def get_templates() -> dict:
    return {
        "templates": list_templates(),
        "shirt_colors": SHIRT_COLORS,
    }


@app.post("/api/validate", response_model=PromptDecision)
def validate_prompt(req: DesignRequest) -> PromptDecision:
    try:
        return evaluate_design_prompt(
            template_id=req.template_id,
            topic=req.topic,
            shirt_text=req.shirt_text,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Prompt validation failed: {exc}") from exc


@app.post("/api/generate", response_model=GenerateResponse)
def generate_design(req: DesignRequest) -> GenerateResponse:
    # Step 1: Always run the low-cost Flash-Lite decision gate before generating an image
    try:
        decision = evaluate_design_prompt(
            template_id=req.template_id,
            topic=req.topic,
            shirt_text=req.shirt_text,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Decision gate error: {exc}") from exc

    if not decision.approved:
        return GenerateResponse(
            approved=False,
            validation=decision,
        )

    # Step 2: Generate stateless transparent RGBA PNG via Vertex AI Model Garden
    try:
        image_result = generate_rgba_design(
            template_id=req.template_id,
            topic=req.topic,
            shirt_text=req.shirt_text,
            art_direction_notes=req.art_direction_notes,
            image_size=req.image_size,
            shirt_color_name=req.shirt_color_name,
            shirt_color_hex=req.shirt_color_hex,
            max_ink_colors=req.max_ink_colors,
            ink_colors=req.ink_colors,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Image generation failed: {exc}") from exc

    return GenerateResponse(
        approved=True,
        validation=decision,
        design_png_base64=image_result["design_png_base64"],
        width=image_result["width"],
        height=image_result["height"],
        native_rgba_used=image_result["native_rgba_used"],
        model_used=image_result["model_used"],
        prompt_used=image_result["prompt_used"],
    )


# Serve built Vue 3 SPA when deployed in production (Docker / Cloud Run)
_FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if _FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = _FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_FRONTEND_DIST / "index.html")
