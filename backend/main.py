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
from tee_agent.image_service import (
    generate_rgba_design,
    recolor_ink_layer,
    separate_ink_layers,
)
from tee_agent.print_package import prepare_silk_screen_export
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
    max_ink_colors: int = Field(default=2, ge=1, le=3, description="Number of spot ink colors (1, 2, or 3).")
    ink_colors: list[str] = Field(default_factory=list, description="Selected spot ink hex colors.")


class GenerateResponse(BaseModel):
    approved: bool
    validation: PromptDecision
    design_png_base64: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    native_rgba_used: Optional[bool] = None
    model_used: Optional[str] = None
    prompt_used: Optional[str] = None
    interaction_id: Optional[str] = None
    ink_colors: list[str] = Field(default_factory=list)


class SeparateLayersRequest(BaseModel):
    design_png_base64: str = Field(..., description="Base64-encoded transparent RGBA PNG artwork.")
    ink_colors: list[str] = Field(..., min_length=1, max_length=3, description="1–3 spot ink hex colors.")
    interaction_id: Optional[str] = Field(default=None, description="Optional NB3 interaction ID from initial generation.")
    image_size: str = Field(default="", description="Optional target resolution: 1K, 2K, or 4K.")


class InkLayerPayload(BaseModel):
    index: int
    label: str
    hex: str
    png_base64: str
    interaction_id: Optional[str] = None
    source: str


class SeparateLayersResponse(BaseModel):
    layers: list[InkLayerPayload]
    method: str
    model_used: str
    note: Optional[str] = None


class RecolorLayerRequest(BaseModel):
    layer_png_base64: str = Field(..., description="Base64-encoded isolated transparent ink layer PNG.")
    from_hex: str = Field(..., description="Current ink hex color.")
    to_hex: str = Field(..., description="Target ink hex color.")
    layer_label: str = Field(default="Ink 1", description="Display label for the ink layer.")
    shirt_color_name: str = Field(default="", description="Active garment color name.")
    shirt_color_hex: str = Field(default="", description="Active garment color hex.")
    image_size: str = Field(default="", description="Optional output resolution: 1K, 2K, or 4K.")
    previous_interaction_id: Optional[str] = Field(
        default=None,
        description="Optional interaction ID for stateful single-plate NB3 recoloring.",
    )


class RecolorLayerResponse(BaseModel):
    layer_png_base64: str
    hex: str
    width: int
    height: int
    native_rgba_used: bool
    model_used: str
    interaction_id: Optional[str] = None
    prompt_used: str


class ExportLayerInput(BaseModel):
    index: int
    label: str
    hex: str
    png_base64: str


class PrepareExportRequest(BaseModel):
    layers: list[ExportLayerInput] = Field(..., min_length=1, max_length=3)
    target_size: str = Field(default="4K", description="Target upscale resolution: 2K or 4K.")
    include_registration_marks: bool = Field(
        default=True, description="Include 4-corner crosshairs and plate slug on film positives."
    )
    template_name: str = Field(default="")
    shirt_color_name: str = Field(default="")
    shirt_color_hex: str = Field(default="#161616")
    design_scale: int = Field(default=72)
    design_offset_x: int = Field(default=0)
    design_offset_y: int = Field(default=0)
    mockup_preview_png_base64: str = Field(default="")


class ExportPlatePayload(BaseModel):
    index: int
    label: str
    hex: str
    rgb: list[int]
    cmyk: list[int]
    filename: str
    png_base64: str
    width: int
    height: int


class PrepareExportResponse(BaseModel):
    target_size: str
    width: int
    height: int
    dpi: int
    upscale_method: str
    note: Optional[str] = None
    estimated_print_width_inches: float
    recommend_underbase: bool
    separations: list[ExportPlatePayload]
    film_positives: list[ExportPlatePayload]
    composite_artwork_png_base64: str
    composite_filename: str
    spec_sheet_text: str
    spec_filename: str
    zip_base64: str
    zip_filename: str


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
        interaction_id=image_result.get("interaction_id"),
        ink_colors=image_result.get("ink_colors", []),
    )


@app.post("/api/separate-layers", response_model=SeparateLayersResponse)
def separate_layers(req: SeparateLayersRequest) -> SeparateLayersResponse:
    try:
        result = separate_ink_layers(
            design_png_base64=req.design_png_base64,
            ink_colors=req.ink_colors,
            interaction_id=req.interaction_id,
            image_size=req.image_size,
        )
        return SeparateLayersResponse(**result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Layer separation failed: {exc}") from exc


@app.post("/api/recolor-layer", response_model=RecolorLayerResponse)
def recolor_layer(req: RecolorLayerRequest) -> RecolorLayerResponse:
    try:
        result = recolor_ink_layer(
            layer_png_base64=req.layer_png_base64,
            from_hex=req.from_hex,
            to_hex=req.to_hex,
            layer_label=req.layer_label,
            shirt_color_name=req.shirt_color_name,
            shirt_color_hex=req.shirt_color_hex,
            image_size=req.image_size,
            previous_interaction_id=req.previous_interaction_id,
        )
        return RecolorLayerResponse(**result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Layer recolor failed: {exc}") from exc


@app.post("/api/prepare-export", response_model=PrepareExportResponse)
def prepare_export(req: PrepareExportRequest) -> PrepareExportResponse:
    try:
        result = prepare_silk_screen_export(
            layers=[layer.model_dump() for layer in req.layers],
            target_size=req.target_size,
            include_registration_marks=req.include_registration_marks,
            template_name=req.template_name,
            shirt_color_name=req.shirt_color_name,
            shirt_color_hex=req.shirt_color_hex,
            design_scale=req.design_scale,
            design_offset_x=req.design_offset_x,
            design_offset_y=req.design_offset_y,
            mockup_preview_png_base64=req.mockup_preview_png_base64,
        )
        return PrepareExportResponse(**result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Export package build failed: {exc}") from exc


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
