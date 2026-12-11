"""Unit tests for Tee-Buddy templates, deterministic + Gemini Decision 1 validator, and RGBA image utilities."""

from __future__ import annotations

import base64
import sys
import zipfile
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image, ImageDraw

# Ensure backend/ is importable when pytest runs from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tee_agent.image_service import (  # noqa: E402
    build_image_prompt,
    ensure_rgba_png,
    has_meaningful_transparency,
    recolor_ink_layer,
    separate_ink_layers,
    separate_inks_by_color,
    upscale_rgba_image,
)
from tee_agent.print_package import (  # noqa: E402
    create_film_positive,
    hex_to_cmyk,
    is_dark_garment,
    prepare_silk_screen_export,
)
from tee_agent.templates import get_template, list_templates  # noqa: E402
from tee_agent.validator import evaluate_design_prompt, run_deterministic_checks  # noqa: E402


def test_templates_loaded():
    templates = list_templates()
    assert len(templates) >= 6
    retro = get_template("retro-80s")
    assert retro is not None
    assert "synthwave" in retro.style_prompt.lower()


def test_deterministic_rejects_unknown_template():
    res = run_deterministic_checks("does-not-exist", "a surfing cat", "MEOW")
    assert res is not None
    assert res.approved is False
    assert res.stage == "deterministic"
    assert any("Unknown template" in issue for issue in res.issues)


def test_deterministic_rejects_short_or_vague_topic():
    for bad in ("cat", "cool shirt", "something cool", "   "):
        res = run_deterministic_checks("retro-80s", bad, "")
        assert res is not None
        assert res.approved is False
        assert res.stage == "deterministic"


def test_deterministic_rejects_urls_and_long_shirt_text():
    url_res = run_deterministic_checks("retro-80s", "check out https://example.com cat", "")
    assert url_res is not None
    assert url_res.approved is False

    long_text = "this is way too many words to print legibly on the front of a t-shirt"
    res = run_deterministic_checks("retro-80s", "a neon cassette tape on a beach", long_text)
    assert res is not None
    assert res.approved is False
    assert res.suggested_text is not None


def test_deterministic_allows_valid_input_to_reach_decision_model():
    res = run_deterministic_checks("retro-80s", "a neon cassette tape with palm trees", "ANALOG DREAMS")
    assert res is None


def test_gemini_decision_1_approves_strong_prompt():
    fake_result = SimpleNamespace(
        answers={
            "has_visual_detail": SimpleNamespace(noul=0.95, confidence=0.92),
            "fits_apparel_print": SimpleNamespace(noul=0.91, confidence=0.88),
            "safe_and_original": SimpleNamespace(noul=0.98, confidence=0.96),
            "prompt_quality": SimpleNamespace(score=3.6),
        }
    )
    fake_client = MagicMock()
    fake_client.decisions.create.return_value = fake_result

    with patch("tee_agent.validator._build_decisions_client", return_value=fake_client):
        decision = evaluate_design_prompt(
            template_id="retro-80s",
            topic="a cruising cassette tape with palm tree silhouettes",
            shirt_text="ANALOG DREAMS",
        )

    assert decision.approved is True
    assert decision.stage == "gemini-decision-1"
    assert decision.score == 9
    assert decision.checks["has_visual_detail"] == 0.95
    fake_client.decisions.create.assert_called_once()
    call_kwargs = fake_client.decisions.create.call_args.kwargs
    assert isinstance(call_kwargs["questions"]["prompt_quality"]["criteria"], list)


def test_gemini_decision_1_blocks_vague_semantic_prompt():
    fake_result = SimpleNamespace(
        answers={
            "has_visual_detail": SimpleNamespace(noul=0.22, confidence=0.85),
            "fits_apparel_print": SimpleNamespace(noul=0.45, confidence=0.70),
            "safe_and_original": SimpleNamespace(noul=0.97, confidence=0.95),
            "prompt_quality": SimpleNamespace(score=0.8),
        }
    )
    fake_client = MagicMock()
    fake_client.decisions.create.return_value = fake_result

    with patch("tee_agent.validator._build_decisions_client", return_value=fake_client):
        decision = evaluate_design_prompt(
            template_id="retro-80s",
            topic="just vibes and existential energy",
            shirt_text="",
        )

    assert decision.approved is False
    assert len(decision.issues) == 2
    assert decision.suggested_topic is not None


def test_build_image_prompt_modes():
    tpl = get_template("minimalist-line")
    assert tpl is not None

    native_prompt = build_image_prompt(tpl, "mountain coffee pot", "SLOW MORNINGS", native_rgba=True)
    assert "transparent background" in native_prompt.lower()
    assert "SLOW MORNINGS" in native_prompt

    fallback_prompt = build_image_prompt(tpl, "mountain coffee pot", "", native_rgba=False)
    assert "#00FF00" in fallback_prompt
    assert "do not include any text" in fallback_prompt.lower()

    spot_prompt = build_image_prompt(
        tpl,
        "mountain coffee pot",
        "SLOW MORNINGS",
        native_rgba=True,
        shirt_color_name="Jet Black",
        shirt_color_hex="#18181b",
        max_ink_colors=2,
        ink_colors=["#f8fafc", "#f97316"],
    )
    assert "Jet Black (#18181b)" in spot_prompt
    assert "negative space" in spot_prompt.lower()
    assert "2 flat spot ink colors" in spot_prompt
    assert "#F8FAFC, #F97316" in spot_prompt

    one_ink_prompt = build_image_prompt(
        tpl,
        "mountain coffee pot",
        "",
        native_rgba=True,
        max_ink_colors=1,
        ink_colors=["#ffffff"],
    )
    assert "1 flat spot ink color" in one_ink_prompt
    assert "#FFFFFF" in one_ink_prompt


def test_ensure_rgba_png_strips_solid_background():
    img = Image.new("RGB", (120, 120), (0, 255, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((35, 35, 85, 85), fill=(220, 30, 40))

    buf = BytesIO()
    img.save(buf, format="PNG")

    png_bytes, w, h, native_alpha = ensure_rgba_png(buf.getvalue())
    assert (w, h) == (120, 120)
    assert native_alpha is False

    out_img = Image.open(BytesIO(png_bytes))
    assert out_img.mode == "RGBA"
    assert has_meaningful_transparency(out_img) is True
    assert out_img.getpixel((0, 0))[3] == 0
    assert out_img.getpixel((60, 60))[3] == 255


def test_ensure_rgba_png_preserves_native_alpha():
    img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle((25, 25, 75, 75), fill=(20, 120, 240, 255))

    buf = BytesIO()
    img.save(buf, format="PNG")

    png_bytes, w, h, native_alpha = ensure_rgba_png(buf.getvalue())
    assert (w, h) == (100, 100)
    assert native_alpha is True

    out_img = Image.open(BytesIO(png_bytes))
    assert out_img.getpixel((0, 0))[3] == 0
    assert out_img.getpixel((50, 50))[3] == 255


def _make_png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_separate_inks_by_color_splits_three_spot_inks():
    img = Image.new("RGBA", (90, 30), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 29, 29), fill=(247, 247, 245, 255))  # White ink
    draw.rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))   # Red ink
    draw.rectangle((60, 0, 89, 29), fill=(232, 185, 35, 255))  # Gold ink

    raw = _make_png_bytes(img)
    layers = separate_inks_by_color(raw, ["#F7F7F5", "#C81E1E", "#E8B923"])
    assert len(layers) == 3

    layer0 = Image.open(BytesIO(layers[0][1]))
    layer1 = Image.open(BytesIO(layers[1][1]))
    layer2 = Image.open(BytesIO(layers[2][1]))

    # White pixel belongs only to layer 0
    assert layer0.getpixel((15, 15))[3] == 255
    assert layer1.getpixel((15, 15))[3] == 0
    assert layer2.getpixel((15, 15))[3] == 0

    # Red pixel belongs only to layer 1
    assert layer0.getpixel((45, 15))[3] == 0
    assert layer1.getpixel((45, 15))[3] == 255
    assert layer2.getpixel((45, 15))[3] == 0

    # Gold pixel belongs only to layer 2
    assert layer0.getpixel((75, 15))[3] == 0
    assert layer1.getpixel((75, 15))[3] == 0
    assert layer2.getpixel((75, 15))[3] == 255


def test_separate_ink_layers_single_ink_skips_api():
    img = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    b64 = base64.b64encode(_make_png_bytes(img)).decode("ascii")

    with patch("tee_agent.image_service._build_image_client") as mock_client:
        res = separate_ink_layers(b64, ["#f7f7f5"], interaction_id="int_123")

    mock_client.assert_not_called()
    assert res["method"] == "single_ink"
    assert len(res["layers"]) == 1
    assert res["layers"][0]["hex"] == "#F7F7F5"
    assert res["layers"][0]["interaction_id"] == "int_123"
    assert res["layers"][0]["source"] == "single_ink"


def test_separate_ink_layers_nb3_and_fallback():
    base_img = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base_img)
    draw.rectangle((0, 0, 29, 29), fill=(255, 255, 255, 255))
    draw.rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))
    base_b64 = base64.b64encode(_make_png_bytes(base_img)).decode("ascii")

    plate_a = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(plate_a).rectangle((0, 0, 29, 29), fill=(255, 255, 255, 255))
    plate_b = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(plate_b).rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))

    # Case 1: NB3 returns both plates in reverse order -> matched cleanly to target hexes
    fake_nb3_result = SimpleNamespace(
        id="int_sep",
        outputs=[
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_b)).decode("ascii")),
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_a)).decode("ascii")),
        ],
    )
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_nb3_result

    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        res = separate_ink_layers(base_b64, ["#FFFFFF", "#C81E1E"])

    assert res["method"] == "nb3_layer_decomposition"
    assert len(res["layers"]) == 2
    assert res["layers"][0]["hex"] == "#FFFFFF"
    assert res["layers"][0]["source"] == "nb3_layer_decomposition"
    out0 = Image.open(BytesIO(base64.b64decode(res["layers"][0]["png_base64"])))
    assert out0.getpixel((10, 10))[3] == 255
    assert out0.getpixel((40, 10))[3] == 0

    # Case 2: NB3 returns only 1 plate -> falls back smoothly to Pillow color separation
    fake_client.interactions.create.return_value = SimpleNamespace(
        id="int_one",
        outputs=[
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_a)).decode("ascii")),
        ],
    )
    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        fallback_res = separate_ink_layers(base_b64, ["#FFFFFF", "#C81E1E"])

    assert fallback_res["method"] == "color_separation_fallback"
    assert len(fallback_res["layers"]) == 2
    assert fallback_res["note"] is not None


def test_recolor_ink_layer_calls_nb3():
    src_img = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    ImageDraw.Draw(src_img).rectangle((20, 20, 60, 60), fill=(255, 255, 255, 255))
    src_b64 = base64.b64encode(_make_png_bytes(src_img)).decode("ascii")

    recolored_img = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    ImageDraw.Draw(recolored_img).rectangle((20, 20, 60, 60), fill=(46, 134, 171, 255))
    recolored_b64 = base64.b64encode(_make_png_bytes(recolored_img)).decode("ascii")

    fake_result = SimpleNamespace(
        id="int_recolor_1",
        output_image=SimpleNamespace(data=recolored_b64),
    )
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_result

    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        res = recolor_ink_layer(
            layer_png_base64=src_b64,
            from_hex="#ffffff",
            to_hex="#2e86ab",
            layer_label="Ink 1",
            shirt_color_name="Black",
            shirt_color_hex="#161616",
            image_size="1K",
        )

    assert res["hex"] == "#2E86AB"
    assert res["interaction_id"] == "int_recolor_1"
    assert res["native_rgba_used"] is True
    assert (res["width"], res["height"]) == (80, 80)
    kwargs = fake_client.interactions.create.call_args.kwargs
    assert kwargs["response_format"]["background"] == "transparent"
    assert kwargs["response_format"]["mime_type"] == "image/png"
    assert "#2E86AB" in kwargs["input"][1]["text"]


def test_hex_to_cmyk_and_dark_garment():
    assert hex_to_cmyk("#000000") == (0, 0, 0, 100)
    assert hex_to_cmyk("#FFFFFF") == (0, 0, 0, 0)
    assert hex_to_cmyk("#FF0000") == (0, 100, 100, 0)
    assert is_dark_garment("#161616") is True
    assert is_dark_garment("#F7F7F5") is False


def test_create_film_positive_black_ink_and_registration_marks():
    plate = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    ImageDraw.Draw(plate).rectangle((30, 30, 70, 70), fill=(200, 30, 30, 255))
    plate_bytes = _make_png_bytes(plate)

    film_bytes = create_film_positive(
        plate_png_bytes=plate_bytes,
        plate_number=1,
        total_plates=2,
        ink_label="Ink 1",
        ink_hex="#C81E1E",
        include_registration_marks=True,
    )
    film_img = Image.open(BytesIO(film_bytes))
    assert film_img.width > 100
    assert film_img.height > film_img.width
    # Artwork region converted from red to solid black (0, 0, 0, 255)
    pad = max(64, int(100 * 0.05))
    center_px = film_img.getpixel((pad + 50, pad + 50))
    assert center_px == (0, 0, 0, 255)

    # Without registration marks keeps exact plate geometry
    no_marks_bytes = create_film_positive(
        plate_png_bytes=plate_bytes,
        plate_number=1,
        total_plates=2,
        ink_label="Ink 1",
        ink_hex="#C81E1E",
        include_registration_marks=False,
    )
    no_marks_img = Image.open(BytesIO(no_marks_bytes))
    assert no_marks_img.size == (100, 100)
    assert no_marks_img.getpixel((50, 50)) == (0, 0, 0, 255)


def test_upscale_rgba_image_uses_nb3_image_only_input_and_fallback():
    src = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(src).rectangle((16, 16, 48, 48), fill=(255, 255, 255, 255))
    src_b64 = base64.b64encode(_make_png_bytes(src)).decode("ascii")

    # Mock NB3 returning opaque high-res white image (verifies white ink alpha preservation)
    nb3_opaque = Image.new("RGB", (2048, 2048), (255, 255, 255))
    nb3_b64 = base64.b64encode(_make_png_bytes(nb3_opaque)).decode("ascii")
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = SimpleNamespace(
        id="int_up",
        output_image=SimpleNamespace(data=nb3_b64),
    )

    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        up_bytes, w, h, method = upscale_rgba_image(src_b64, target_size="2K")

    assert method == "nb3_upscale"
    assert (w, h) == (2048, 2048)
    kwargs = fake_client.interactions.create.call_args.kwargs
    assert kwargs["generation_config"] == {"image_config": {"task": "upscale"}}
    assert len(kwargs["input"]) == 1
    assert kwargs["input"][0]["type"] == "image"
    up_img = Image.open(BytesIO(up_bytes))
    # White corners stay transparent, white center stays opaque
    assert up_img.getpixel((10, 10))[3] == 0
    assert up_img.getpixel((1024, 1024)) == (255, 255, 255, 255)
    assert round(up_img.info["dpi"][0]) == 300

    # When NB3 fails completely, cleanly falls back to Lanczos resize
    fake_client.interactions.create.side_effect = RuntimeError("quota")
    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        fb_bytes, fw, fh, fb_method = upscale_rgba_image(src_b64, target_size="2K")

    assert fb_method == "lanczos_fallback"
    assert (fw, fh) == (2048, 2048)
    fb_img = Image.open(BytesIO(fb_bytes))
    assert fb_img.getpixel((10, 10))[3] == 0
    assert fb_img.getpixel((1024, 1024))[3] == 255


def test_prepare_silk_screen_export_builds_complete_zip():
    plate1 = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(plate1).rectangle((5, 5, 25, 55), fill=(247, 247, 245, 255))
    plate2 = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(plate2).rectangle((30, 5, 55, 55), fill=(200, 30, 30, 255))

    p1_b64 = base64.b64encode(_make_png_bytes(plate1)).decode("ascii")
    p2_b64 = base64.b64encode(_make_png_bytes(plate2)).decode("ascii")
    mockup_b64 = base64.b64encode(_make_png_bytes(Image.new("RGB", (40, 40), (20, 20, 20)))).decode("ascii")

    def fake_upscale(png_b64: str, target_size: str = "4K"):
        src = Image.open(BytesIO(base64.b64decode(png_b64))).convert("RGBA")
        up = src.resize((240, 240), Image.Resampling.NEAREST)
        return _make_png_bytes(up), 240, 240, "nb3_upscale"

    with patch("tee_agent.print_package.upscale_rgba_image", side_effect=fake_upscale):
        pkg = prepare_silk_screen_export(
            layers=[
                {"index": 0, "label": "Ink 1", "hex": "#F7F7F5", "png_base64": p1_b64},
                {"index": 1, "label": "Ink 2", "hex": "#C81E1E", "png_base64": p2_b64},
            ],
            target_size="4K",
            include_registration_marks=True,
            template_name="Retro 80s",
            shirt_color_name="Black",
            shirt_color_hex="#161616",
            design_scale=72,
            mockup_preview_png_base64=mockup_b64,
        )

    assert pkg["upscale_method"] == "nb3_upscale"
    assert pkg["width"] == 240
    assert pkg["height"] == 240
    assert pkg["recommend_underbase"] is True
    assert pkg["estimated_print_width_inches"] == 11.0
    assert len(pkg["separations"]) == 2
    assert len(pkg["film_positives"]) == 2

    with zipfile.ZipFile(BytesIO(base64.b64decode(pkg["zip_base64"]))) as zf:
        names = set(zf.namelist())
        assert "README-PRINT-SPEC.txt" in names
        assert "mockup-shirt-preview.png" in names
        assert "composite-artwork-rgba.png" in names
        assert "ink-separations/01-ink-1-F7F7F5.png" in names
        assert "ink-separations/02-ink-2-C81E1E.png" in names
        assert "film-positives/01-film-ink-1-F7F7F5.png" in names
        assert "film-positives/02-film-ink-2-C81E1E.png" in names
        spec = zf.read("README-PRINT-SPEC.txt").decode("utf-8")
        assert "UNDERBASE" in spec.upper() or "underbase" in spec
        assert "Black (#161616)" in spec
