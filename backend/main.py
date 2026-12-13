"""FastAPI web server bridging the Vue.js frontend with Vertex AI & Google ADK."""

from __future__ import annotations

import binascii
import logging
from pathlib import Path
from typing import Annotated, Literal, NoReturn, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import UnidentifiedImageError
from pydantic import BaseModel, Field, model_validator

from tee_agent.config import get_settings
from tee_agent.image_service import (
    generate_rgba_design,
    recolor_ink_layer,
    separate_ink_layers,
    upscale_ink_layers,
)
from tee_agent.templates import SHIRT_COLORS, list_templates
from tee_agent.validator import PromptDecision, evaluate_design_prompt

app = FastAPI(
    title="Tee-Buddy API",
    version="0.1.0",
    description="Stateless AI t-shirt design generator powered by Google Cloud Vertex AI and Google ADK.",
)

logger = logging.getLogger(__name__)


def _raise_api_error(action: str, exc: Exception) -> NoReturn:
    if isinstance(exc, HTTPException):
        raise exc
    # Check binascii.Error before ValueError because binascii.Error subclasses ValueError.
    if isinstance(exc, (binascii.Error, UnidentifiedImageError)):
        raise HTTPException(
            status_code=400,
            detail="Invalid image payload: expected a valid base64-encoded PNG.",
        ) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    logger.exception("%s failed", action)
    raise HTTPException(
        status_code=500,
        detail=f"{action} failed due to an upstream service error. Please try again.",
    ) from exc

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


HexColor = Annotated[str, Field(pattern=r"^#?[0-9A-Fa-f]{6}$")]
ImageSize = Literal["1K", "2K", "4K"]
UpscaleSize = Literal["2K", "4K"]


class DesignRequest(BaseModel):
    template_id: str = Field(..., description="Selected template style ID.")
    topic: str = Field(..., description="Visual description of the shirt artwork.")
    shirt_text: str = Field(default="", description="Optional short text to render on the shirt.")
    art_direction_notes: str = Field(default="", description="Optional extra art direction.")
    image_size: Optional[ImageSize] = Field(default=None, description="Optional output resolution: 1K, 2K, or 4K.")
    shirt_color_name: str = Field(default="", description="Target garment color name (for negative-space contrast).")
    shirt_color_hex: Optional[HexColor] = Field(default=None, description="Target garment color hex (e.g., #18181b).")
    max_ink_colors: int = Field(default=2, ge=1, le=3, description="Number of spot ink colors (1, 2, or 3).")
    ink_colors: list[HexColor] = Field(default_factory=list, max_length=3, description="Selected spot ink hex colors.")

    @model_validator(mode="after")
    def _validate_ink_color_count(self) -> "DesignRequest":
        if self.ink_colors and len(self.ink_colors) != self.max_ink_colors:
            raise ValueError(
                f"len(ink_colors) ({len(self.ink_colors)}) must equal max_ink_colors ({self.max_ink_colors})."
            )
        return self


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
    ink_colors: list[HexColor] = Field(..., min_length=1, max_length=3, description="1–3 spot ink hex colors.")
    interaction_id: Optional[str] = Field(default=None, description="Optional NB3 interaction ID from initial generation.")
    image_size: Optional[ImageSize] = Field(default=None, description="Optional target resolution: 1K, 2K, or 4K.")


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
    prompt_used: Optional[str] = None
    previous_interaction_id_used: Optional[str] = None


class RecolorLayerRequest(BaseModel):
    layer_png_base64: str = Field(..., description="Base64-encoded isolated transparent ink layer PNG.")
    from_hex: HexColor = Field(..., description="Current ink hex color.")
    to_hex: HexColor = Field(..., description="Target ink hex color.")
    layer_label: str = Field(default="Ink 1", description="Display label for the ink layer.")
    shirt_color_name: str = Field(default="", description="Active garment color name.")
    shirt_color_hex: Optional[HexColor] = Field(default=None, description="Active garment color hex.")
    image_size: Optional[ImageSize] = Field(default=None, description="Optional output resolution: 1K, 2K, or 4K.")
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


class UpscaleLayerInput(BaseModel):
    index: int
    label: str
    hex: HexColor
    png_base64: str


class UpscaleLayersRequest(BaseModel):
    layers: list[UpscaleLayerInput] = Field(..., min_length=1, max_length=3)
    target_size: UpscaleSize = Field(default="4K", description="Target NB3 upscale resolution: 2K or 4K.")


class UpscaledLayerPayload(BaseModel):
    index: int
    label: str
    hex: str
    filename: str
    png_base64: str
    width: int
    height: int


class UpscaleLayersResponse(BaseModel):
    target_size: str
    width: int
    height: int
    upscale_method: str
    note: Optional[str] = None
    model_used: str = ""
    task_config: dict = Field(default_factory=dict)
    layers: list[UpscaledLayerPayload]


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
            art_direction_notes=req.art_direction_notes,
        )
    except Exception as exc:
        _raise_api_error("Prompt validation", exc)


@app.post("/api/generate", response_model=GenerateResponse)
def generate_design(req: DesignRequest) -> GenerateResponse:
    # Step 1: Check the prompt with a cheap Gemini Decision 1 gate to avoid spending image tokens on weak inputs
    try:
        decision = evaluate_design_prompt(
            template_id=req.template_id,
            topic=req.topic,
            shirt_text=req.shirt_text,
            art_direction_notes=req.art_direction_notes,
        )
    except Exception as exc:
        _raise_api_error("Decision gate check", exc)

    if not decision.approved:
        return GenerateResponse(
            approved=False,
            validation=decision,
        )

    # Step 2: Generate a stateless transparent RGBA graphic using Nano Banana 3
    try:
        image_result = generate_rgba_design(
            template_id=req.template_id,
            topic=req.topic,
            shirt_text=req.shirt_text,
            art_direction_notes=req.art_direction_notes,
            image_size=req.image_size or "",
            shirt_color_name=req.shirt_color_name,
            shirt_color_hex=req.shirt_color_hex or "",
            max_ink_colors=req.max_ink_colors,
            ink_colors=req.ink_colors,
        )
    except Exception as exc:
        _raise_api_error("Image generation", exc)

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
            image_size=req.image_size or "",
        )
        return SeparateLayersResponse(**result)
    except Exception as exc:
        _raise_api_error("Layer separation", exc)


@app.post("/api/recolor-layer", response_model=RecolorLayerResponse)
def recolor_layer(req: RecolorLayerRequest) -> RecolorLayerResponse:
    try:
        result = recolor_ink_layer(
            layer_png_base64=req.layer_png_base64,
            from_hex=req.from_hex,
            to_hex=req.to_hex,
            layer_label=req.layer_label,
            shirt_color_name=req.shirt_color_name,
            shirt_color_hex=req.shirt_color_hex or "",
            image_size=req.image_size or "",
            previous_interaction_id=req.previous_interaction_id,
        )
        return RecolorLayerResponse(**result)
    except Exception as exc:
        _raise_api_error("Layer recolor", exc)


@app.post("/api/upscale-layers", response_model=UpscaleLayersResponse)
def upscale_layers(req: UpscaleLayersRequest) -> UpscaleLayersResponse:
    try:
        result = upscale_ink_layers(
            layers=[layer.model_dump() for layer in req.layers],
            target_size=req.target_size,
        )
        return UpscaleLayersResponse(**result)
    except Exception as exc:
        _raise_api_error("Upscale", exc)


# Serve built Vue 3 SPA when deployed in production (Docker / Cloud Run)
_FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if (_FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=_FRONTEND_DIST / "assets"), name="assets")


def _resolve_spa_response(dist_dir: Path, full_path: str) -> FileResponse:
    trimmed = full_path.lstrip("/")
    if trimmed == "api" or trimmed.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not Found")
    if not dist_dir.is_dir():
        raise HTTPException(status_code=404, detail="Not Found")

    dist_root = dist_dir.resolve()
    if full_path:
        candidate = (dist_root / full_path).resolve()
        if not candidate.is_relative_to(dist_root):
            raise HTTPException(status_code=404, detail="Not Found")
        if candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(dist_root / "index.html")


@app.get("/{full_path:path}")
def serve_spa(full_path: str) -> FileResponse:
    return _resolve_spa_response(_FRONTEND_DIST, full_path)
