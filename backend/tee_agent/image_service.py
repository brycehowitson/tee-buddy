"""Stateless RGBA t-shirt design generation, NB3 layer separation, and exact-HEX recolor."""

from __future__ import annotations

import base64
import itertools
import logging
import re
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from typing import Any

from google import genai
from google.genai import types
from PIL import Image, ImageChops

from .config import get_settings
from .templates import DesignTemplate, get_template

logger = logging.getLogger(__name__)

_DEFAULT_INK_COLORS = ("#F7F7F5", "#C81E1E", "#E8B923")
_ALLOWED_IMAGE_SIZES = {"1K", "2K", "4K"}
_UPSCALE_PIXEL_MAP = {"2K": 2048, "4K": 4096}
_HEX6_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")


def _normalize_hex(hex_color: str) -> str:
    raw = (hex_color or "").strip()
    if not _HEX6_RE.match(raw):
        raise ValueError(f"Invalid 6-digit hex color: {hex_color!r}")
    return f"#{raw.lstrip('#').upper()}"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = _normalize_hex(hex_color).lstrip("#")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _resolve_ink_colors(max_ink_colors: int, ink_colors: list[str] | None = None) -> list[str]:
    """Validate requested ink count (1..3) and return deduplicated normalized HEX spot colors."""
    count = int(max_ink_colors)
    if not (1 <= count <= 3):
        raise ValueError("max_ink_colors must be between 1 and 3.")
    if not ink_colors:
        return list(_DEFAULT_INK_COLORS[:count])
    if len(ink_colors) != count:
        raise ValueError(
            f"ink_colors length ({len(ink_colors)}) must match max_ink_colors ({count})."
        )
    return list(dict.fromkeys(_normalize_hex(raw) for raw in ink_colors))


def _resolve_image_size(image_size: str, fallback: str = "1K") -> str:
    raw = (image_size or fallback or "1K").strip().upper()
    if raw not in _ALLOWED_IMAGE_SIZES:
        raise ValueError(f"Invalid image_size {image_size!r}; expected one of 1K, 2K, 4K.")
    return raw


def _resolve_upscale_size(target_size: str) -> str:
    raw = (target_size or "4K").strip().upper()
    if raw not in _UPSCALE_PIXEL_MAP:
        raise ValueError(f"Invalid target_size {target_size!r}; expected 2K or 4K.")
    return raw


def build_image_prompt(
    template: DesignTemplate,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
    native_rgba: bool = False,
    shirt_color_name: str = "",
    shirt_color_hex: str = "",
    max_ink_colors: int = 2,
    ink_colors: list[str] | None = None,
) -> str:
    """Compose a focused print-ready t-shirt graphic prompt using 1–3 flat spot inks."""
    clean_inks = _resolve_ink_colors(max_ink_colors, ink_colors)
    ink_count = len(clean_inks)
    noun = "color" if ink_count == 1 else "colors"
    ink_list = ", ".join(clean_inks)

    parts = [
        "Create a single centered t-shirt graphic artwork ready for screen printing.",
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
        shirt_desc = (
            f"{shirt_color_name} ({shirt_color_hex})"
            if (shirt_color_name and shirt_color_hex)
            else (shirt_color_name or shirt_color_hex)
        )
        parts.append(
            f"Target garment color: {shirt_desc}. Design for strong contrast against this shirt color, "
            "and leave interior cutouts and background areas completely transparent so the shirt fabric "
            "itself acts as negative space and part of the composition."
        )

    parts.append(
        f"Screen-print ink limit: Strictly use ONLY {ink_count} flat spot ink {noun}: {ink_list}. "
        "Keep each spot ink color cleanly separated in distinct flat graphic regions, bold linework, "
        "or crisp halftone dots with zero photographic gradients or extra intermediate colors, "
        "letting the transparent negative space (shirt fabric) act as an extra color."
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


def _snap_plate_rgb_to_hex(plate_img: Image.Image, target_hex: str) -> Image.Image:
    """Snap RGB of every visible pixel (alpha > 0) to the exact flat spot HEX while preserving alpha."""
    rgba = plate_img.convert("RGBA")
    alpha = rgba.getchannel("A")
    rgb = _hex_to_rgb(target_hex)
    flat_plate = Image.new("RGBA", rgba.size, (*rgb, 255))
    flat_plate.putalpha(alpha)
    out = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    mask = alpha.point(lambda a: 255 if a > 0 else 0, mode="1")
    out.paste(flat_plate, (0, 0), mask)
    return out


def _decode_rgba_base64(png_base64: str) -> tuple[bytes, Image.Image]:
    """Strictly decode a base64-encoded image payload to raw bytes and an RGBA Pillow image."""
    raw = base64.b64decode((png_base64 or "").strip(), validate=True)
    img = Image.open(BytesIO(raw)).convert("RGBA")
    return raw, img


def _decode_image_payload(data: Any) -> bytes | None:
    if isinstance(data, bytes):
        return data
    if isinstance(data, str) and data.strip():
        return base64.b64decode(data)
    return None


def _read_attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _extract_image_from_block(block: Any) -> bytes | None:
    if block is None:
        return None
    direct_bytes = _read_attr(block, "image_bytes")
    if direct_bytes is not None:
        decoded = _decode_image_payload(direct_bytes)
        if decoded:
            return decoded

    inline = _read_attr(block, "inline_data")
    if inline is not None:
        decoded = _decode_image_payload(_read_attr(inline, "data"))
        if decoded:
            return decoded

    block_type = _read_attr(block, "type")
    if block_type == "image" or (block_type is None and _read_attr(block, "data") is not None):
        decoded = _decode_image_payload(_read_attr(block, "data"))
        if decoded:
            return decoded
    return None


def _extract_images_from_interaction(result: Any) -> list[bytes]:
    """Extract all image payloads from an Interactions API response object cleanly."""
    collected: list[bytes] = []
    seen: set[bytes] = set()

    def _add(blob: bytes | None) -> None:
        if blob and blob not in seen:
            seen.add(blob)
            collected.append(blob)

    for block in _read_attr(result, "outputs") or []:
        _add(_extract_image_from_block(block))

    for step in _read_attr(result, "steps") or []:
        step_img = _read_attr(step, "output_image")
        if step_img is not None:
            _add(_decode_image_payload(_read_attr(step_img, "data")))
            _add(_decode_image_payload(_read_attr(step_img, "image_bytes")))
        for item in _read_attr(step, "content") or []:
            _add(_extract_image_from_block(item))

    if not collected:
        single = _read_attr(result, "output_image")
        if single is not None:
            _add(_decode_image_payload(_read_attr(single, "data")))
            _add(_decode_image_payload(_read_attr(single, "image_bytes")))

    return collected


def generate_rgba_design(
    template_id: str,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
    image_size: str = "",
    shirt_color_name: str = "",
    shirt_color_hex: str = "",
    max_ink_colors: int = 2,
    ink_colors: list[str] | None = None,
) -> dict:
    """Call Nano Banana 3 (v1beta Interactions API with native RGBA) or fallback Gemini Image model."""
    template = get_template(template_id)
    if template is None:
        raise ValueError(f"Unknown template_id: {template_id}")

    settings = get_settings()
    chosen_size = _resolve_image_size(image_size, settings.image_size or "1K")

    clean_inks = _resolve_ink_colors(max_ink_colors, ink_colors)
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
        max_ink_colors=len(clean_inks),
        ink_colors=clean_inks,
    )

    raw_bytes: bytes | None = None
    interaction_id: str | None = None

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
        interaction_id = getattr(result, "id", None)
        extracted = _extract_images_from_interaction(result)
        if extracted:
            raw_bytes = extracted[0]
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
        "interaction_id": interaction_id,
        "ink_colors": clean_inks,
    }


def separate_inks_by_color(raw_png_bytes: bytes, ink_colors: list[str]) -> list[tuple[str, bytes]]:
    """Fast C-accelerated Pillow fallback: split an RGBA graphic into 1–3 spot ink PNG layers."""
    clean_inks = list(dict.fromkeys(_normalize_hex(c) for c in ink_colors))[:3]
    if not clean_inks:
        clean_inks = [_DEFAULT_INK_COLORS[0]]

    rgba = Image.open(BytesIO(raw_png_bytes)).convert("RGBA")
    rgb = rgba.convert("RGB")
    alpha = rgba.getchannel("A")

    first_rgb = _hex_to_rgb(clean_inks[0])
    palette_data: list[int] = []
    for hex_c in clean_inks:
        palette_data.extend(_hex_to_rgb(hex_c))
    # Fill remaining entries with first ink RGB so unused palette slots never create a phantom black target.
    remaining_slots = 256 - len(clean_inks)
    for _ in range(remaining_slots):
        palette_data.extend(first_rgb)

    palette_img = Image.new("P", (1, 1))
    palette_img.putpalette(palette_data)
    indexed = rgb.quantize(palette=palette_img, dither=Image.Dither.NONE)

    ink_count = len(clean_inks)
    results: list[tuple[str, bytes]] = []
    for idx, hex_c in enumerate(clean_inks):
        if idx == 0:
            mask = indexed.point(lambda p, n=ink_count: 255 if (p == 0 or p >= n) else 0, mode="L")
        else:
            mask = indexed.point(lambda p, target=idx: 255 if p == target else 0, mode="L")
        layer_alpha = ImageChops.darker(alpha, mask)
        layer_img = rgba.copy()
        layer_img.putalpha(layer_alpha)
        buf = BytesIO()
        layer_img.save(buf, format="PNG")
        results.append((hex_c, buf.getvalue()))

    return results


def _alpha_weighted_avg_rgb(img: Image.Image) -> tuple[float, float, float]:
    small = img.convert("RGBA").resize((64, 64), Image.Resampling.BILINEAR)
    r_sum = g_sum = b_sum = w_sum = 0.0
    for r, g, b, a in small.getdata():
        if a > 20:
            w = float(a)
            r_sum += r * w
            g_sum += g * w
            b_sum += b * w
            w_sum += w
    if w_sum <= 0:
        return (128.0, 128.0, 128.0)
    return (r_sum / w_sum, g_sum / w_sum, b_sum / w_sum)


def _active_alpha_count(alpha: Image.Image, threshold: int = 20) -> int:
    return sum(alpha.histogram()[threshold:])


def _plate_base_coverage(plate_alpha: Image.Image, base_alpha: Image.Image, base_count: int) -> float:
    if base_count <= 0:
        return 1.0
    overlap = ImageChops.darker(plate_alpha, base_alpha)
    return _active_alpha_count(overlap) / base_count


def _match_layers_to_inks(
    layer_images: list[Image.Image],
    ink_colors: list[str],
) -> list[tuple[str, Image.Image]]:
    """Filter out empty plates and match returned RGBA layers to target ink HEX colors."""
    non_empty: list[Image.Image] = []
    for img in layer_images:
        rgba = img if img.mode == "RGBA" else img.convert("RGBA")
        _, max_alpha = rgba.getchannel("A").getextrema()
        if max_alpha >= 10:
            non_empty.append(rgba)

    candidates = non_empty[:6]
    n_inks = len(ink_colors)
    if len(candidates) < n_inks:
        raise ValueError(f"Expected at least {n_inks} non-empty layers, got {len(candidates)}")

    layer_avgs = [_alpha_weighted_avg_rgb(img) for img in candidates]
    target_rgbs = [_hex_to_rgb(c) for c in ink_colors]

    best_perm: tuple[int, ...] | None = None
    best_cost = float("inf")
    for perm in itertools.permutations(range(len(candidates)), n_inks):
        cost = 0.0
        for ink_idx, layer_idx in enumerate(perm):
            ar, ag, ab = layer_avgs[layer_idx]
            tr, tg, tb = target_rgbs[ink_idx]
            cost += (ar - tr) ** 2 + (ag - tg) ** 2 + (ab - tb) ** 2
        if cost < best_cost:
            best_cost = cost
            best_perm = perm

    assert best_perm is not None
    return [(ink_colors[i], candidates[best_perm[i]]) for i in range(n_inks)]


def _select_valid_nb3_plates(
    parsed_entries: list[tuple[Image.Image, bool]],
    clean_inks: list[str],
    base_alpha: Image.Image,
) -> tuple[list[tuple[str, Image.Image]] | None, str | None]:
    """Match NB3 candidate plates to inks and reject full-composite picks or incomplete artwork coverage."""
    base_count = _active_alpha_count(base_alpha)
    n_inks = len(clean_inks)
    entries = parsed_entries

    if len(entries) > n_inks and n_inks > 1:
        # NB3 sometimes returns the composite plus separated plates; discard composite candidates if enough plates remain.
        filtered = [
            (img, is_native)
            for img, is_native in entries
            if not (is_native and _plate_base_coverage(img.getchannel("A"), base_alpha, base_count) >= 0.95)
        ]
        if len(filtered) >= n_inks:
            entries = filtered

    if len(entries) < n_inks:
        return None, None

    matched_imgs = _match_layers_to_inks([img for img, _ in entries], clean_inks)
    native_by_id = {id(img): is_native for img, is_native in entries}

    union_alpha = Image.new("L", base_alpha.size, 0)
    for _, plate_img in matched_imgs:
        plate_alpha = plate_img.getchannel("A")
        union_alpha = ImageChops.lighter(union_alpha, plate_alpha)
        if n_inks > 1 and native_by_id.get(id(plate_img), True):
            if _plate_base_coverage(plate_alpha, base_alpha, base_count) >= 0.95:
                return None, "NB3 returned a composite plate instead of isolated ink layers; completed Pillow spot separation."

    if _plate_base_coverage(union_alpha, base_alpha, base_count) < 0.90:
        return None, "NB3 plates covered under 90% of artwork; completed Pillow spot separation."

    return matched_imgs, None


def separate_ink_layers(
    design_png_base64: str,
    ink_colors: list[str],
    interaction_id: str | None = None,
    image_size: str = "",
) -> dict:
    """Separate a generated graphic into 1–3 registered transparent ink layers via NB3 or Pillow fallback."""
    clean_inks = _resolve_ink_colors(len(ink_colors), ink_colors)
    raw_png_bytes, base_img = _decode_rgba_base64(design_png_base64)
    settings = get_settings()

    if len(clean_inks) == 1:
        return {
            "layers": [
                {
                    "index": 0,
                    "label": "Ink 1",
                    "hex": clean_inks[0],
                    "png_base64": design_png_base64,
                    "interaction_id": interaction_id,
                    "source": "single_ink",
                }
            ],
            "method": "single_ink",
            "model_used": settings.image_model_id,
            "note": None,
            "prompt_used": None,
            "previous_interaction_id_used": None,
        }

    base_w, base_h = base_img.size
    base_alpha = base_img.getchannel("A")

    chosen_size = _resolve_image_size(image_size, settings.image_size or "1K")

    ink_spec = ", ".join(f"Layer {i + 1}: {hx}" for i, hx in enumerate(clean_inks))
    decompose_prompt = (
        f"Decompose this screen-print t-shirt graphic into {len(clean_inks)} separate full-canvas "
        f"registered transparent RGBA layers—one isolated plate for each spot ink color ({ink_spec}). "
        "Keep every element at its exact original coordinates, size, and alignment. "
        "Each output layer must contain only that single spot ink color with a fully transparent background "
        "(alpha = 0 everywhere else) and zero overlap or added elements."
    )

    nb3_layers_returned = 0
    note: str | None = None
    chained_id: str | None = None

    if "nano-banana-3" in settings.image_model_id:
        client = _build_image_client(use_v1beta=True)
        response_format = {
            "type": "image",
            "background": "transparent",
            "mime_type": "image/png",
            "aspect_ratio": "1:1",
            "image_size": chosen_size,
        }
        result = None
        extracted_blobs: list[bytes] = []
        if interaction_id:
            try:
                # Reuse the multi-turn NB3 interaction state so layer separation doesn't re-upload PNG bytes
                result = client.interactions.create(
                    model=settings.image_model_id,
                    previous_interaction_id=interaction_id,
                    input=decompose_prompt,
                    response_format=response_format,
                )
                extracted_blobs = _extract_images_from_interaction(result)
                if extracted_blobs:
                    chained_id = interaction_id
                else:
                    logger.warning(
                        "NB3 previous_interaction_id decomposition returned no images; retrying with image payload."
                    )
                    result = None
                    chained_id = None
            except Exception as exc:
                logger.warning("NB3 previous_interaction_id decomposition retry with image payload: %s", exc)
                result = None
                chained_id = None

        if result is None:
            try:
                result = client.interactions.create(
                    model=settings.image_model_id,
                    input=[
                        {
                            "type": "image",
                            "mime_type": "image/png",
                            "data": design_png_base64,
                        },
                        {
                            "type": "text",
                            "text": decompose_prompt,
                        },
                    ],
                    response_format=response_format,
                )
                extracted_blobs = _extract_images_from_interaction(result)
            except Exception as exc:
                logger.warning("NB3 layer decomposition failed; using Pillow spot separation: %s", exc)
                result = None

        coverage_note: str | None = None
        if result is not None and extracted_blobs:
            parsed_entries: list[tuple[Image.Image, bool]] = []
            for blob in extracted_blobs:
                try:
                    raw_layer = Image.open(BytesIO(blob))
                    native_alpha = has_meaningful_transparency(raw_layer)
                    layer_img = raw_layer.convert("RGBA")
                    if layer_img.size != (base_w, base_h):
                        layer_img = layer_img.resize((base_w, base_h), Image.Resampling.LANCZOS)
                    if not native_alpha:
                        # Clip opaque NB3 decomposition plates to the base artwork's alpha instead of corner flood-filling (which erases white ink).
                        layer_img.putalpha(base_alpha)
                    _, max_a = layer_img.getchannel("A").getextrema()
                    if max_a >= 10:
                        parsed_entries.append((layer_img, native_alpha))
                except Exception as exc:
                    logger.warning("Skipping unreadable NB3 layer payload: %s", exc)

            nb3_layers_returned = len(parsed_entries)
            matched, coverage_note = _select_valid_nb3_plates(parsed_entries, clean_inks, base_alpha)
            if matched is not None:
                layers_out = []
                for idx, (hex_c, layer_img) in enumerate(matched):
                    buf = BytesIO()
                    layer_img.save(buf, format="PNG")
                    layers_out.append(
                        {
                            "index": idx,
                            "label": f"Ink {idx + 1}",
                            "hex": hex_c,
                            "png_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
                            "interaction_id": None,
                            "source": "nb3_layer_decomposition",
                        }
                    )
                return {
                    "layers": layers_out,
                    "method": "nb3_layer_decomposition",
                    "model_used": settings.image_model_id,
                    "note": None,
                    "prompt_used": decompose_prompt,
                    "previous_interaction_id_used": chained_id,
                }

        note = coverage_note or (
            f"NB3 returned {nb3_layers_returned} separate layer(s); completed {len(clean_inks)}-ink spot separation."
            if nb3_layers_returned > 0
            else f"Completed {len(clean_inks)}-ink spot separation for per-ink preview & recolor."
        )

    fallback_pairs = separate_inks_by_color(raw_png_bytes, clean_inks)
    layers_out = []
    for idx, (hex_c, png_bytes) in enumerate(fallback_pairs):
        layers_out.append(
            {
                "index": idx,
                "label": f"Ink {idx + 1}",
                "hex": hex_c,
                "png_base64": base64.b64encode(png_bytes).decode("ascii"),
                "interaction_id": None,
                "source": "color_separation_fallback",
            }
        )

    return {
        "layers": layers_out,
        "method": "color_separation_fallback",
        "model_used": settings.image_model_id,
        "note": note,
        "prompt_used": decompose_prompt,
        "previous_interaction_id_used": chained_id,
    }


def recolor_ink_layer(
    layer_png_base64: str,
    from_hex: str,
    to_hex: str,
    layer_label: str = "Ink 1",
    shirt_color_name: str = "",
    shirt_color_hex: str = "",
    image_size: str = "",
    previous_interaction_id: str | None = None,
) -> dict:
    """Recolor a single isolated transparent ink plate to an exact HEX via Nano Banana 3."""
    settings = get_settings()
    from_norm = _normalize_hex(from_hex)
    to_norm = _normalize_hex(to_hex)

    _, src_img = _decode_rgba_base64(layer_png_base64)
    src_w, src_h = src_img.size

    chosen_size = _resolve_image_size(image_size, settings.image_size or "1K")

    shirt_note = ""
    if shirt_color_name or shirt_color_hex:
        shirt_desc = (
            f"{shirt_color_name} ({shirt_color_hex})"
            if (shirt_color_name and shirt_color_hex)
            else (shirt_color_name or shirt_color_hex)
        )
        shirt_note = f"The graphic will print onto a {shirt_desc} shirt, so keep ink coverage crisp and opaque. "

    recolor_prompt = (
        f"Recolor all ink pixels in this isolated transparent screen-print layer ({layer_label}) "
        f"from {from_norm} to the exact flat spot color HEX {to_norm}. "
        f"{shirt_note}"
        "Preserve the exact silhouette, coordinates, scale, linework, halftone dots, and completely "
        "transparent RGBA background (alpha = 0 outside the ink) with zero spatial drift or extra elements."
    )

    result = None
    extracted: list[bytes] = []
    if "nano-banana-3" in settings.image_model_id:
        client = _build_image_client(use_v1beta=True)
        response_format = {
            "type": "image",
            "background": "transparent",
            "mime_type": "image/png",
            "aspect_ratio": "1:1",
            "image_size": chosen_size,
        }

        if previous_interaction_id:
            try:
                result = client.interactions.create(
                    model=settings.image_model_id,
                    previous_interaction_id=previous_interaction_id,
                    input=recolor_prompt,
                    response_format=response_format,
                )
                extracted = _extract_images_from_interaction(result)
                if not extracted:
                    logger.warning(
                        "NB3 previous_interaction_id recolor returned no images; retrying with image input."
                    )
                    result = None
            except Exception as exc:
                logger.warning("NB3 previous_interaction_id recolor fallback to image input: %s", exc)
                result = None

        if result is None:
            try:
                result = client.interactions.create(
                    model=settings.image_model_id,
                    input=[
                        {
                            "type": "image",
                            "mime_type": "image/png",
                            "data": layer_png_base64,
                        },
                        {
                            "type": "text",
                            "text": recolor_prompt,
                        },
                    ],
                    response_format=response_format,
                )
                extracted = _extract_images_from_interaction(result)
            except Exception as exc:
                logger.warning("NB3 recolor failed; falling back to flat spot fill: %s", exc)
                result = None
                extracted = []

    if extracted:
        raw_out = Image.open(BytesIO(extracted[0]))
        native_alpha = has_meaningful_transparency(raw_out)
        out_img = raw_out.convert("RGBA")
        if out_img.size != (src_w, src_h):
            out_img = out_img.resize((src_w, src_h), Image.Resampling.LANCZOS)
        if not native_alpha:
            # Restore alpha from the source plate rather than corner flood-filling (which erases white ink).
            out_img.putalpha(src_img.getchannel("A"))
        # Snap ink pixels to the exact target spot HEX so screen plates stay flat and true to the swatch.
        out_img = _snap_plate_rgb_to_hex(out_img, to_norm)
        interaction_out = getattr(result, "id", None)
    else:
        native_alpha = has_meaningful_transparency(src_img)
        out_img = _snap_plate_rgb_to_hex(src_img, to_norm)
        interaction_out = None

    buf = BytesIO()
    out_img.save(buf, format="PNG")
    png_bytes = buf.getvalue()
    out_w, out_h = out_img.size

    return {
        "layer_png_base64": base64.b64encode(png_bytes).decode("ascii"),
        "hex": to_norm,
        "width": out_w,
        "height": out_h,
        "native_rgba_used": native_alpha,
        "model_used": settings.image_model_id,
        "interaction_id": interaction_out,
        "prompt_used": recolor_prompt,
    }


def upscale_rgba_image(
    png_base64: str,
    target_size: str = "4K",
) -> tuple[bytes, int, int, str]:
    """Direct-upscale a transparent RGBA plate to 2K or 4K via NB3 task='upscale' or Lanczos fallback."""
    settings = get_settings()
    chosen_size = _resolve_upscale_size(target_size)
    target_px = _UPSCALE_PIXEL_MAP[chosen_size]

    _, src_img = _decode_rgba_base64(png_base64)

    if "nano-banana-3" in settings.image_model_id:
        client = _build_image_client(use_v1beta=True)
        # NB3 task='upscale' requires image-only input (text prompts cause 400 Invalid Argument).
        payload_input = [
            {
                "type": "image",
                "mime_type": "image/png",
                "data": png_base64,
            }
        ]
        gen_cfg = {"image_config": {"task": "upscale"}}

        result = None
        for resp_fmt in (
            {
                "type": "image",
                "background": "transparent",
                "image_size": chosen_size,
                "mime_type": "image/png",
            },
            {
                "type": "image",
                "image_size": chosen_size,
                "mime_type": "image/png",
            },
        ):
            try:
                result = client.interactions.create(
                    model=settings.image_model_id,
                    input=payload_input,
                    generation_config=gen_cfg,
                    response_format=resp_fmt,
                )
                break
            except Exception as exc:
                logger.warning("NB3 upscale attempt failed (%s): %s", resp_fmt.get("background", "auto"), exc)
                result = None

        if result is not None:
            extracted = _extract_images_from_interaction(result)
            if extracted:
                up_img = Image.open(BytesIO(extracted[0]))
                native_alpha = has_meaningful_transparency(up_img)
                up_img = up_img.convert("RGBA")
                # Force exact target_px dimensions so independently upscaled ink plates stay registered.
                if up_img.size != (target_px, target_px):
                    up_img = up_img.resize((target_px, target_px), Image.Resampling.LANCZOS)
                if not native_alpha:
                    # Preserve alpha from source plate cleanly (never corner-flood white ink).
                    upscaled_alpha = src_img.getchannel("A").resize(
                        (target_px, target_px), Image.Resampling.LANCZOS
                    )
                    up_img.putalpha(upscaled_alpha)

                out = BytesIO()
                # Optimize lossless PNG compression to keep 2K/4K payloads lean over HTTP.
                up_img.save(out, format="PNG", optimize=True)
                return out.getvalue(), up_img.width, up_img.height, "nb3_upscale"

    logger.warning("Using high-quality Lanczos upscale fallback for %s export.", chosen_size)
    resized = src_img.resize((target_px, target_px), Image.Resampling.LANCZOS)
    out = BytesIO()
    resized.save(out, format="PNG", optimize=True)
    return out.getvalue(), resized.width, resized.height, "lanczos_fallback"


def upscale_ink_layers(
    layers: list[dict],
    target_size: str = "4K",
) -> dict:
    """Upscale 1–3 visible ink layers via NB3 task='upscale' (called per-layer for Cloud Run's 32 MiB limit)."""
    if not layers:
        raise ValueError("At least one visible ink layer is required to upscale.")

    settings = get_settings()
    chosen_size = _resolve_upscale_size(target_size)

    with ThreadPoolExecutor(max_workers=min(3, len(layers))) as executor:
        upscaled_results = list(
            executor.map(
                lambda layer: upscale_rgba_image(layer["png_base64"], target_size=chosen_size),
                layers,
            )
        )

    _, out_w, out_h, _ = upscaled_results[0]
    methods_used: set[str] = set()
    plates_out: list[dict] = []

    for pos, (layer, (raw_bytes, w, h, method)) in enumerate(
        zip(layers, upscaled_results), start=1
    ):
        methods_used.add(method)
        hex_norm = _normalize_hex(layer["hex"])
        hex_slug = hex_norm.lstrip("#")
        plate_num = int(layer.get("index", pos - 1)) + 1
        plates_out.append(
            {
                "index": layer.get("index", pos - 1),
                "label": layer.get("label") or f"Ink {plate_num}",
                "hex": hex_norm,
                "filename": f"tee-buddy-ink-{plate_num}-{hex_slug}.png",
                "png_base64": base64.b64encode(raw_bytes).decode("ascii"),
                "width": w,
                "height": h,
            }
        )

    if methods_used == {"nb3_upscale"}:
        aggregate_method = "nb3_upscale"
        note = None
    elif "nb3_upscale" in methods_used:
        aggregate_method = "mixed"
        note = "Some layers used Lanczos upscaling after NB3 returned a fallback."
    else:
        aggregate_method = "lanczos_fallback"
        note = f"Upscaled to {chosen_size} via high-quality Lanczos resampling."

    return {
        "target_size": chosen_size,
        "width": out_w,
        "height": out_h,
        "upscale_method": aggregate_method,
        "note": note,
        "model_used": settings.image_model_id,
        "task_config": {
            "input_mode": "image_only",
            "generation_config": {"image_config": {"task": "upscale"}},
            "response_format": {
                "type": "image",
                "background": "transparent",
                "image_size": chosen_size,
                "mime_type": "image/png",
            },
        },
        "layers": plates_out,
    }
