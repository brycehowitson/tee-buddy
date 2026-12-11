"""Silk-screen print shop export builder: upscaled separations, black film positives, spec sheet, and ZIP."""

from __future__ import annotations

import base64
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from .image_service import _hex_to_rgb, _normalize_hex, upscale_rgba_image


def hex_to_cmyk(hex_color: str) -> tuple[int, int, int, int]:
    """Convert a HEX color string into integer CMYK percentages (0–100)."""
    r, g, b = _hex_to_rgb(hex_color)
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    k = 1.0 - max(rf, gf, bf)
    if k >= 0.9999:
        return (0, 0, 0, 100)
    c = round(((1.0 - rf - k) / (1.0 - k)) * 100)
    m = round(((1.0 - gf - k) / (1.0 - k)) * 100)
    y = round(((1.0 - bf - k) / (1.0 - k)) * 100)
    return (c, m, y, round(k * 100))


def is_dark_garment(hex_color: str) -> bool:
    """Return True when garment luminance indicates a dark fabric needing an underbase screen."""
    r, g, b = _hex_to_rgb(hex_color)
    return (0.299 * r + 0.587 * g + 0.114 * b) < 130


def create_film_positive(
    plate_png_bytes: bytes,
    plate_number: int,
    total_plates: int,
    ink_label: str,
    ink_hex: str,
    include_registration_marks: bool = True,
) -> bytes:
    """Convert an ink plate PNG into a solid opaque black 300-DPI film positive with optional reg marks."""
    img = Image.open(BytesIO(plate_png_bytes)).convert("RGBA")
    w, h = img.size
    alpha = img.getchannel("A")

    black_plate = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    black_plate.putalpha(alpha)

    if not include_registration_marks:
        out = BytesIO()
        black_plate.save(out, format="PNG", dpi=(300, 300))
        return out.getvalue()

    pad = max(64, int(w * 0.05))
    footer = max(72, int(h * 0.045))
    canvas_w = w + pad * 2
    canvas_h = h + pad * 2 + footer

    canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    canvas.paste(black_plate, (pad, pad))

    draw = ImageDraw.Draw(canvas)
    mark_offset = pad // 2
    mark_r = max(14, int(pad * 0.24))
    arm = int(mark_r * 1.45)
    stroke = max(2, round(w / 1000))
    black = (0, 0, 0, 255)

    corners = (
        (mark_offset, mark_offset),
        (canvas_w - mark_offset, mark_offset),
        (mark_offset, h + pad * 2 - mark_offset),
        (canvas_w - mark_offset, h + pad * 2 - mark_offset),
    )
    for cx, cy in corners:
        draw.ellipse(
            (cx - mark_r, cy - mark_r, cx + mark_r, cy + mark_r),
            outline=black,
            width=stroke,
        )
        draw.line((cx - arm, cy, cx + arm, cy), fill=black, width=stroke)
        draw.line((cx, cy - arm, cx, cy + arm), fill=black, width=stroke)

    font_size = max(18, int(footer * 0.42))
    try:
        font = ImageFont.load_default(size=font_size)
    except TypeError:
        font = ImageFont.load_default()

    slug = f"PLATE {plate_number}/{total_plates}  |  {ink_label.upper()}  |  {_normalize_hex(ink_hex)}  |  300 DPI"
    draw.text((pad, h + pad * 2 + max(8, (footer - font_size) // 2)), slug, fill=black, font=font)

    out = BytesIO()
    canvas.save(out, format="PNG", dpi=(300, 300))
    return out.getvalue()


def build_print_spec_text(
    template_name: str,
    shirt_color_name: str,
    shirt_color_hex: str,
    width: int,
    height: int,
    dpi: int,
    design_scale: int,
    design_offset_x: int,
    design_offset_y: int,
    estimated_print_width_inches: float,
    recommend_underbase: bool,
    separations: list[dict],
    film_positives: list[dict],
    has_mockup: bool,
) -> str:
    """Build a silk-screen production job ticket (README-PRINT-SPEC.txt)."""
    phys_w = width / dpi
    phys_h = height / dpi
    shirt_norm = _normalize_hex(shirt_color_hex)

    lines = [
        "================================================================",
        "TEE-BUDDY — SILK-SCREEN PRINT SHOP PRODUCTION SPEC",
        "================================================================",
        f"Style / Template : {template_name or 'Custom Screen Print'}",
        f"Garment Blank    : Style 2001 Fine Jersey (100% Cotton)",
        f"Garment Color    : {shirt_color_name or shirt_norm} ({shirt_norm})",
        "Negative Space   : Transparent cutouts show garment fabric (do NOT print ground color)",
        f"Underbase Screen : {'RECOMMENDED — dark garment; flash white underbase or high-opacity plastisol' if recommend_underbase else 'Not required on light/mid garment (optional for heavy coverage)'}",
        "",
        "PLACEMENT & DIMENSIONS",
        "----------------------------------------------------------------",
        "Location         : Front Center Chest",
        f"Est. Print Width : ~{estimated_print_width_inches:.1f} inches (scale {design_scale}%)",
        f"Center Offset    : Vertical {design_offset_y:+d}px, Horizontal {design_offset_x:+d}px",
        f"Artwork Canvas   : {width} x {height} px @ {dpi} DPI ({phys_w:.2f}\" x {phys_h:.2f}\" max square)",
        "",
        f"SPOT INK SCHEDULE ({len(separations)} {'SCREEN' if len(separations) == 1 else 'SCREENS'})",
        "----------------------------------------------------------------",
    ]

    for sep, film in zip(separations, film_positives):
        r, g, b = sep["rgb"]
        c, m, y, k = sep["cmyk"]
        lines.extend(
            [
                f"Plate {sep['index'] + 1} — {sep['label']}",
                f"  Spot Color     : {sep['hex']}   RGB({r}, {g}, {b})   CMYK({c}%, {m}%, {y}%, {k}%)",
                f"  Color Sep File : {sep['filename']}",
                f"  Film Positive  : {film['filename']} (100% K solid black + registration)",
            ]
        )

    lines.extend(
        [
            "",
            "PACKAGE MANIFEST",
            "----------------------------------------------------------------",
            "  README-PRINT-SPEC.txt        : This screen-print job ticket",
            "  composite-artwork-rgba.png   : Combined full-color transparent artwork proof",
        ]
    )
    if has_mockup:
        lines.append("  mockup-shirt-preview.png     : Composite garment placement proof")
    lines.extend(
        [
            "  ink-separations/*.png        : Individual spot-color transparent ink plates",
            "  film-positives/*.png         : Solid-black 300-DPI film positives ready for screen burning",
            "================================================================",
        ]
    )
    return "\n".join(lines) + "\n"


def prepare_silk_screen_export(
    layers: list[dict],
    target_size: str = "4K",
    include_registration_marks: bool = True,
    template_name: str = "",
    shirt_color_name: str = "",
    shirt_color_hex: str = "#161616",
    design_scale: int = 72,
    design_offset_x: int = 0,
    design_offset_y: int = 0,
    mockup_preview_png_base64: str = "",
) -> dict:
    """Upscale visible plates via NB3, generate black film positives, spec sheet, and print-ready ZIP."""
    if not layers:
        raise ValueError("At least one visible ink layer is required to build an export package.")

    chosen_size = (target_size or "4K").upper()
    if chosen_size not in {"2K", "4K"}:
        chosen_size = "4K"

    dpi = 300

    # Upscale all visible ink plates concurrently via NB3 (or Lanczos fallback).
    with ThreadPoolExecutor(max_workers=min(3, len(layers))) as executor:
        upscaled_results = list(
            executor.map(
                lambda layer: upscale_rgba_image(layer["png_base64"], target_size=chosen_size),
                layers,
            )
        )

    first_bytes, out_w, out_h, _ = upscaled_results[0]
    _ = first_bytes  # dimension reference

    aligned_plates: list[Image.Image] = []
    aligned_bytes_list: list[bytes] = []
    methods_used: set[str] = set()

    for raw_bytes, w, h, method in upscaled_results:
        methods_used.add(method)
        plate_img = Image.open(BytesIO(raw_bytes)).convert("RGBA")
        if (w, h) != (out_w, out_h):
            plate_img = plate_img.resize((out_w, out_h), Image.Resampling.LANCZOS)
        buf = BytesIO()
        plate_img.save(buf, format="PNG", dpi=(dpi, dpi))
        aligned_plates.append(plate_img)
        aligned_bytes_list.append(buf.getvalue())

    if methods_used == {"nb3_upscale"}:
        aggregate_method = "nb3_upscale"
        note = None
    elif "nb3_upscale" in methods_used:
        aggregate_method = "mixed"
        note = "Some plates used local Lanczos upscaling after NB3 returned a fallback."
    else:
        aggregate_method = "lanczos_fallback"
        note = "Upscaled to 300-DPI target resolution via Lanczos resampling."

    # Composite visible upscaled plates onto a unified transparent canvas.
    composite_artwork = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    for plate_img in aligned_plates:
        composite_artwork = Image.alpha_composite(composite_artwork, plate_img)

    comp_buf = BytesIO()
    composite_artwork.save(comp_buf, format="PNG", dpi=(dpi, dpi))
    composite_bytes = comp_buf.getvalue()
    composite_b64 = base64.b64encode(composite_bytes).decode("ascii")

    total_plates = len(layers)
    separations: list[dict] = []
    film_positives: list[dict] = []
    film_bytes_list: list[bytes] = []

    for plate_pos, (layer, plate_bytes) in enumerate(zip(layers, aligned_bytes_list), start=1):
        hex_norm = _normalize_hex(layer["hex"])
        hex_slug = hex_norm.lstrip("#")
        rgb = list(_hex_to_rgb(hex_norm))
        cmyk = list(hex_to_cmyk(hex_norm))
        label = layer.get("label") or f"Ink {plate_pos}"

        sep_filename = f"ink-separations/{plate_pos:02d}-ink-{plate_pos}-{hex_slug}.png"
        separations.append(
            {
                "index": layer.get("index", plate_pos - 1),
                "label": label,
                "hex": hex_norm,
                "rgb": rgb,
                "cmyk": cmyk,
                "filename": sep_filename,
                "png_base64": base64.b64encode(plate_bytes).decode("ascii"),
                "width": out_w,
                "height": out_h,
            }
        )

        film_bytes = create_film_positive(
            plate_png_bytes=plate_bytes,
            plate_number=plate_pos,
            total_plates=total_plates,
            ink_label=label,
            ink_hex=hex_norm,
            include_registration_marks=include_registration_marks,
        )
        film_img = Image.open(BytesIO(film_bytes))
        film_filename = f"film-positives/{plate_pos:02d}-film-ink-{plate_pos}-{hex_slug}.png"
        film_bytes_list.append(film_bytes)
        film_positives.append(
            {
                "index": layer.get("index", plate_pos - 1),
                "label": label,
                "hex": hex_norm,
                "rgb": rgb,
                "cmyk": cmyk,
                "filename": film_filename,
                "png_base64": base64.b64encode(film_bytes).decode("ascii"),
                "width": film_img.width,
                "height": film_img.height,
            }
        )

    estimated_print_width_inches = round(11.0 * (design_scale / 72.0), 1)
    recommend_underbase = is_dark_garment(shirt_color_hex)

    mockup_bytes: bytes | None = None
    if mockup_preview_png_base64.strip():
        clean_b64 = mockup_preview_png_base64.split(",", 1)[-1]
        mockup_bytes = base64.b64decode(clean_b64)

    spec_sheet_text = build_print_spec_text(
        template_name=template_name,
        shirt_color_name=shirt_color_name,
        shirt_color_hex=shirt_color_hex,
        width=out_w,
        height=out_h,
        dpi=dpi,
        design_scale=design_scale,
        design_offset_x=design_offset_x,
        design_offset_y=design_offset_y,
        estimated_print_width_inches=estimated_print_width_inches,
        recommend_underbase=recommend_underbase,
        separations=separations,
        film_positives=film_positives,
        has_mockup=mockup_bytes is not None,
    )

    zip_buf = BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w") as zf:
        zf.writestr("README-PRINT-SPEC.txt", spec_sheet_text, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("composite-artwork-rgba.png", composite_bytes, compress_type=zipfile.ZIP_STORED)
        if mockup_bytes is not None:
            zf.writestr("mockup-shirt-preview.png", mockup_bytes, compress_type=zipfile.ZIP_STORED)
        for sep, sep_bytes in zip(separations, aligned_bytes_list):
            zf.writestr(sep["filename"], sep_bytes, compress_type=zipfile.ZIP_STORED)
        for film, f_bytes in zip(film_positives, film_bytes_list):
            zf.writestr(film["filename"], f_bytes, compress_type=zipfile.ZIP_STORED)

    return {
        "target_size": chosen_size,
        "width": out_w,
        "height": out_h,
        "dpi": dpi,
        "upscale_method": aggregate_method,
        "note": note,
        "estimated_print_width_inches": estimated_print_width_inches,
        "recommend_underbase": recommend_underbase,
        "separations": separations,
        "film_positives": film_positives,
        "composite_artwork_png_base64": composite_b64,
        "composite_filename": "composite-artwork-rgba.png",
        "spec_sheet_text": spec_sheet_text,
        "spec_filename": "README-PRINT-SPEC.txt",
        "zip_base64": base64.b64encode(zip_buf.getvalue()).decode("ascii"),
        "zip_filename": "tee-buddy-silk-screen-package.zip",
    }
