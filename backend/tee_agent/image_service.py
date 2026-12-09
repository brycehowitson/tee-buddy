"""Stateless RGBA t-shirt design image generation via Vertex AI Model Garden."""

from __future__ import annotations

import base64
from collections import deque
from io import BytesIO

from google import genai
from google.genai import types
from PIL import Image

from .config import get_settings
from .templates import DesignTemplate, get_template


def build_image_prompt(
    template: DesignTemplate,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
    native_rgba: bool = False,
    shirt_color_name: str = "",
    shirt_color_hex: str = "",
    max_ink_colors: int = 0,
    ink_colors: list[str] | None = None,
) -> str:
    """Compose a focused print-ready t-shirt graphic prompt."""
    parts = [
        "Create a single centered t-shirt graphic artwork ready for apparel printing.",
        f"Visual subject: {topic.strip()}.",
        f"Art style: {template.style_prompt}.",
    ]
    if shirt_text.strip():
        parts.append(
            f'Include the exact text "{shirt_text.strip()}" using {template.typography_style}. '
            "Ensure every letter is spelled accurately, bold, and clearly legible."
        )
    else:
        parts.append("Do not include any text or lettering in the graphic.")

    if shirt_color_name or shirt_color_hex:
        shirt_desc = f"{shirt_color_name} ({shirt_color_hex})" if (shirt_color_name and shirt_color_hex) else (shirt_color_name or shirt_color_hex)
        parts.append(
            f"Target garment color: {shirt_desc}. Design for strong contrast against this shirt color, "
            "and leave interior cutouts and background areas completely transparent so the shirt fabric "
            "itself acts as negative space and part of the composition."
        )

    if max_ink_colors in (1, 2, 3):
        clean_inks = [c.strip() for c in (ink_colors or []) if c and c.strip()][:max_ink_colors]
        noun = "color" if max_ink_colors == 1 else "colors"
        if clean_inks:
            ink_list = ", ".join(clean_inks)
            parts.append(
                f"Screen-print ink limit: Strictly use ONLY {max_ink_colors} flat spot ink {noun}: {ink_list}. "
                "Do not introduce extra colors or smooth photographic gradients—use crisp vector shapes, "
                "bold linework, or halftone dots, letting the transparent negative space (shirt fabric) act as an extra color."
            )
        else:
            parts.append(
                f"Screen-print ink limit: Strictly limit the artwork to at most {max_ink_colors} flat spot ink {noun} "
                "that contrast cleanly against the shirt fabric. Avoid gradients and use transparent negative space as an extra color."
            )

    if art_direction_notes.strip():
        parts.append(f"Additional art direction: {art_direction_notes.strip()}.")

    if native_rgba:
        parts.append(
            "Output a clean RGBA image with a fully transparent background (alpha = 0 outside the artwork and in negative-space cutouts). "
            "Do NOT draw a t-shirt, mockup, frame, or checkerboard background—only the isolated graphic."
        )
    else:
        parts.append(
            "Isolate the entire graphic cleanly on a flat, uniform solid #00FF00 chroma-key green background "
            "with crisp edges and no drop shadows fading into the background. "
            "Do NOT draw a t-shirt, mockup, or checkerboard—only the isolated graphic."
        )

    return " ".join(parts)


def has_meaningful_transparency(img: Image.Image) -> bool:
    """Check whether an RGBA image actually contains transparent pixels."""
    if img.mode != "RGBA":
        return False
    alpha = img.getchannel("A")
    min_alpha, _ = alpha.getextrema()
    return min_alpha < 250


def strip_uniform_background_to_rgba(
    img: Image.Image,
    tolerance: int = 58,
    feather: int = 24,
) -> Image.Image:
    """Fallback: flood-fill from image corners to turn a uniform backdrop into transparent RGBA."""
    rgba = img.convert("RGBA")
    width, height = rgba.size
    pixels = rgba.load()

    # Sample corner pixels to determine background color
    corners = [
        pixels[0, 0][:3],
        pixels[width - 1, 0][:3],
        pixels[0, height - 1][:3],
        pixels[width - 1, height - 1][:3],
    ]
    bg_r = sum(c[0] for c in corners) // 4
    bg_g = sum(c[1] for c in corners) // 4
    bg_b = sum(c[2] for c in corners) // 4

    def color_dist(rgb: tuple[int, int, int]) -> float:
        return ((rgb[0] - bg_r) ** 2 + (rgb[1] - bg_g) ** 2 + (rgb[2] - bg_b) ** 2) ** 0.5

    visited = bytearray(width * height)
    queue: deque[tuple[int, int]] = deque()

    # Seed flood fill from all 4 borders
    for x in range(width):
        for y in (0, height - 1):
            idx = y * width + x
            if not visited[idx]:
                visited[idx] = 1
                queue.append((x, y))
    for y in range(height):
        for x in (0, width - 1):
            idx = y * width + x
            if not visited[idx]:
                visited[idx] = 1
                queue.append((x, y))

    max_dist = tolerance + feather
    while queue:
        cx, cy = queue.popleft()
        r, g, b, a = pixels[cx, cy]
        dist = color_dist((r, g, b))
        if dist <= tolerance:
            pixels[cx, cy] = (r, g, b, 0)
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < width and 0 <= ny < height:
                    nidx = ny * width + nx
                    if not visited[nidx]:
                        visited[nidx] = 1
                        queue.append((nx, ny))
        elif dist < max_dist:
            # Soft feather on anti-aliased edges
            ratio = (dist - tolerance) / max(feather, 1)
            new_alpha = int(a * ratio)
            pixels[cx, cy] = (r, g, b, new_alpha)

    return rgba


def ensure_rgba_png(raw_image_bytes: bytes) -> tuple[bytes, int, int, bool]:
    """Ensure output bytes are a transparent RGBA PNG; return (png_bytes, w, h, native_alpha)."""
    img = Image.open(BytesIO(raw_image_bytes))
    native_alpha = has_meaningful_transparency(img)
    if not native_alpha:
        img = strip_uniform_background_to_rgba(img)
    else:
        img = img.convert("RGBA")

    out = BytesIO()
    img.save(out, format="PNG")
    return out.getvalue(), img.width, img.height, native_alpha


_ALLOWED_IMAGE_SIZES = {"1K", "2K", "4K"}


def _build_image_client(use_v1beta: bool) -> genai.Client:
    settings = get_settings()
    http_opts = {"api_version": "v1beta"} if use_v1beta else None
    if settings.gemini_api_key and "nano-banana" in settings.image_model_id:
        return genai.Client(
            vertexai=False,
            api_key=settings.gemini_api_key,
            http_options=http_opts,
        )
    return genai.Client(
        vertexai=True,
        project=settings.project_id,
        location=settings.region,
        http_options=http_opts,
    )


def generate_rgba_design(
    template_id: str,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
    image_size: str = "",
    shirt_color_name: str = "",
    shirt_color_hex: str = "",
    max_ink_colors: int = 0,
    ink_colors: list[str] | None = None,
) -> dict:
    """Call Nano Banana 3 (v1beta Interactions API with native RGBA) or fallback Gemini Image model."""
    template = get_template(template_id)
    if template is None:
        raise ValueError(f"Unknown template_id: {template_id}")

    settings = get_settings()
    chosen_size = (image_size or settings.image_size or "1K").upper()
    if chosen_size not in _ALLOWED_IMAGE_SIZES:
        chosen_size = "1K"

    use_interactions_rgba = (
        settings.image_native_rgba and "nano-banana-3" in settings.image_model_id
    )

    prompt = build_image_prompt(
        template=template,
        topic=topic,
        shirt_text=shirt_text,
        art_direction_notes=art_direction_notes,
        native_rgba=settings.image_native_rgba,
        shirt_color_name=shirt_color_name,
        shirt_color_hex=shirt_color_hex,
        max_ink_colors=max_ink_colors,
        ink_colors=ink_colors,
    )

    raw_bytes: bytes | None = None

    if use_interactions_rgba:
        client = _build_image_client(use_v1beta=True)
        result = client.interactions.create(
            model=settings.image_model_id,
            input=prompt,
            response_format={
                "type": "image",
                "background": "transparent",
                "mime_type": "image/png",
                "aspect_ratio": "1:1",
                "image_size": chosen_size,
            },
        )
        asset = getattr(result, "output_image", None)
        if asset and getattr(asset, "data", None):
            raw_bytes = (
                base64.b64decode(asset.data)
                if isinstance(asset.data, str)
                else asset.data
            )
    else:
        client = _build_image_client(use_v1beta=False)
        response = client.models.generate_content(
            model=settings.image_model_id,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
            ),
        )
        if response.candidates:
            for part in response.candidates[0].content.parts:
                if part.inline_data and part.inline_data.data:
                    raw_bytes = part.inline_data.data
                    break

    if not raw_bytes:
        raise RuntimeError(
            f"Model '{settings.image_model_id}' did not return image bytes. "
            "Verify the model ID and API permissions."
        )

    png_bytes, width, height, native_alpha = ensure_rgba_png(raw_bytes)
    encoded = base64.b64encode(png_bytes).decode("ascii")

    return {
        "design_png_base64": encoded,
        "width": width,
        "height": height,
        "native_rgba_used": native_alpha,
        "model_used": settings.image_model_id,
        "image_size": chosen_size,
        "prompt_used": prompt,
    }
