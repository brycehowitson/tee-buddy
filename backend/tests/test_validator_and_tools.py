"""Unit tests for Tee-Buddy templates, deterministic + Gemini Decision 1 validator, and RGBA image utilities."""

from __future__ import annotations

import base64
from dataclasses import replace
import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pytest

# Ensure backend/ is importable when pytest runs from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from tee_agent.config import Settings, get_settings  # noqa: E402
from tee_agent.image_service import (  # noqa: E402
    _build_image_client,
    _resolve_ink_colors,
    build_image_prompt,
    ensure_rgba_png,
    has_meaningful_transparency,
    recolor_ink_layer,
    separate_ink_layers,
    separate_inks_by_color,
    upscale_ink_layers,
    upscale_rgba_image,
)
from tee_agent.templates import get_template, list_templates  # noqa: E402
from tee_agent.validator import (  # noqa: E402
    _build_decisions_client,
    clear_decision_cache,
    evaluate_design_prompt,
    run_deterministic_checks,
)


@pytest.fixture(autouse=True)
def _reset_decision_cache():
    clear_decision_cache()
    yield
    clear_decision_cache()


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
    assert decision.input_sent is not None and "ANALOG DREAMS" in decision.input_sent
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
    assert res["prompt_used"] is not None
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

    # When NB3 fails completely, cleanly falls back to Lanczos resize
    fake_client.interactions.create.side_effect = RuntimeError("quota")
    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        fb_bytes, fw, fh, fb_method = upscale_rgba_image(src_b64, target_size="2K")

    assert fb_method == "lanczos_fallback"
    assert (fw, fh) == (2048, 2048)
    fb_img = Image.open(BytesIO(fb_bytes))
    assert fb_img.getpixel((10, 10))[3] == 0
    assert fb_img.getpixel((1024, 1024))[3] == 255


def test_upscale_ink_layers_returns_aligned_upscaled_plates():
    plate1 = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(plate1).rectangle((5, 5, 25, 55), fill=(247, 247, 245, 255))
    plate2 = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(plate2).rectangle((30, 5, 55, 55), fill=(200, 30, 30, 255))

    p1_b64 = base64.b64encode(_make_png_bytes(plate1)).decode("ascii")
    p2_b64 = base64.b64encode(_make_png_bytes(plate2)).decode("ascii")

    def fake_upscale(png_b64: str, target_size: str = "4K"):
        src = Image.open(BytesIO(base64.b64decode(png_b64))).convert("RGBA")
        up = src.resize((240, 240), Image.Resampling.NEAREST)
        return _make_png_bytes(up), 240, 240, "nb3_upscale"

    with patch("tee_agent.image_service.upscale_rgba_image", side_effect=fake_upscale):
        res = upscale_ink_layers(
            layers=[
                {"index": 0, "label": "Ink 1", "hex": "#F7F7F5", "png_base64": p1_b64},
                {"index": 1, "label": "Ink 2", "hex": "#C81E1E", "png_base64": p2_b64},
            ],
            target_size="4K",
        )

    assert res["target_size"] == "4K"
    assert res["width"] == 240
    assert res["height"] == 240
    assert res["upscale_method"] == "nb3_upscale"
    assert res["model_used"] != ""
    assert res["task_config"]["generation_config"] == {"image_config": {"task": "upscale"}}
    assert len(res["layers"]) == 2
    assert res["layers"][0]["filename"] == "tee-buddy-ink-1-F7F7F5.png"
    assert res["layers"][1]["filename"] == "tee-buddy-ink-2-C81E1E.png"


def test_spa_route_blocks_path_traversal_and_unknown_api_paths(tmp_path):
    (tmp_path / "secret.txt").write_text("top-secret", encoding="utf-8")
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html>SPA</html>", encoding="utf-8")
    (dist_dir / "robots.txt").write_text("User-agent: *", encoding="utf-8")

    with pytest.raises(main.HTTPException) as exc:
        main._resolve_spa_response(dist_dir, "../secret.txt")
    assert exc.value.status_code == 404

    with patch.object(main, "_FRONTEND_DIST", dist_dir):
        client = TestClient(main.app)
        traversal_resp = client.get("/..%2fsecret.txt")
        assert traversal_resp.status_code == 404
        assert "top-secret" not in traversal_resp.text

        api_resp = client.get("/api/unknown-endpoint")
        assert api_resp.status_code == 404

        file_resp = client.get("/robots.txt")
        assert file_resp.status_code == 200
        assert "User-agent" in file_resp.text

        spa_resp = client.get("/design/preview")
        assert spa_resp.status_code == 200
        assert "<html>SPA</html>" in spa_resp.text


def test_decision_gate_includes_and_validates_art_direction_notes():
    url_res = run_deterministic_checks(
        "retro-80s",
        "a neon cassette tape on a beach",
        "",
        "see https://evil.example",
    )
    assert url_res is not None
    assert url_res.approved is False

    long_notes_res = run_deterministic_checks(
        "retro-80s",
        "a neon cassette tape on a beach",
        "",
        "x" * 260,
    )
    assert long_notes_res is not None
    assert long_notes_res.approved is False

    fake_result = SimpleNamespace(
        answers={
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.91),
            "safe_and_original": SimpleNamespace(noul=0.98),
            "prompt_quality": SimpleNamespace(score=3.5),
        }
    )
    fake_client = MagicMock()
    fake_client.decisions.create.return_value = fake_result

    with patch("tee_agent.validator._build_decisions_client", return_value=fake_client):
        decision = evaluate_design_prompt(
            template_id="retro-80s",
            topic="a neon cassette tape on a beach",
            shirt_text="ANALOG",
            art_direction_notes="halftone distress",
        )

    assert decision.approved is True
    assert decision.input_sent is not None
    assert "Art Direction Notes: halftone distress" in decision.input_sent
    call_kwargs = fake_client.decisions.create.call_args.kwargs
    assert "Art Direction Notes: halftone distress" in call_kwargs["input"]


def test_white_ink_survives_opaque_nb3_recolor_and_separation():
    # Recolor: source plate has transparent corners and central ink; NB3 returns an opaque solid white RGB image
    src_img = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    ImageDraw.Draw(src_img).rectangle((20, 20, 60, 60), fill=(200, 30, 30, 255))
    src_b64 = base64.b64encode(_make_png_bytes(src_img)).decode("ascii")

    opaque_white_rgb = Image.new("RGB", (80, 80), (247, 247, 245))
    opaque_white_b64 = base64.b64encode(_make_png_bytes(opaque_white_rgb)).decode("ascii")

    fake_client = MagicMock()
    fake_client.interactions.create.return_value = SimpleNamespace(
        id="int_recolor_white",
        output_image=SimpleNamespace(data=opaque_white_b64),
    )

    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        rec_res = recolor_ink_layer(
            layer_png_base64=src_b64,
            from_hex="#C81E1E",
            to_hex="#F7F7F5",
            layer_label="Ink 1",
        )

    assert rec_res["native_rgba_used"] is False
    rec_out = Image.open(BytesIO(base64.b64decode(rec_res["layer_png_base64"])))
    assert rec_out.getpixel((0, 0))[3] == 0
    assert rec_out.getpixel((40, 40))[3] == 255

    # Separation: base artwork has white + red shapes; NB3 returns opaque solid #F7F7F5 RGB for plate 1
    base_img = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base_img)
    draw.rectangle((10, 5, 25, 25), fill=(247, 247, 245, 255))
    draw.rectangle((35, 5, 50, 25), fill=(200, 30, 30, 255))
    base_b64 = base64.b64encode(_make_png_bytes(base_img)).decode("ascii")

    opaque_plate1 = Image.new("RGB", (60, 30), (247, 247, 245))
    trans_plate2 = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(trans_plate2).rectangle((35, 5, 50, 25), fill=(200, 30, 30, 255))

    fake_sep_client = MagicMock()
    fake_sep_client.interactions.create.return_value = SimpleNamespace(
        id="int_sep_white",
        outputs=[
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(opaque_plate1)).decode("ascii")),
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(trans_plate2)).decode("ascii")),
        ],
    )

    with patch("tee_agent.image_service._build_image_client", return_value=fake_sep_client):
        sep_res = separate_ink_layers(base_b64, ["#F7F7F5", "#C81E1E"])

    assert sep_res["method"] == "nb3_layer_decomposition"
    white_layer = Image.open(BytesIO(base64.b64decode(sep_res["layers"][0]["png_base64"])))
    assert white_layer.getpixel((0, 0))[3] == 0
    assert white_layer.getpixel((15, 15))[3] == 255


def test_upscale_rgba_image_resizes_nonstandard_nb3_dimensions():
    src = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(src).rectangle((16, 16, 48, 48), fill=(200, 30, 30, 255))
    src_b64 = base64.b64encode(_make_png_bytes(src)).decode("ascii")

    nb3_4000 = Image.new("RGBA", (4000, 4000), (0, 0, 0, 0))
    ImageDraw.Draw(nb3_4000).rectangle((1000, 1000, 3000, 3000), fill=(200, 30, 30, 255))
    nb3_b64 = base64.b64encode(_make_png_bytes(nb3_4000)).decode("ascii")

    fake_client = MagicMock()
    fake_client.interactions.create.return_value = SimpleNamespace(
        id="int_up_4000",
        output_image=SimpleNamespace(data=nb3_b64),
    )

    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        up_bytes, w, h, method = upscale_rgba_image(src_b64, target_size="4K")

    assert method == "nb3_upscale"
    assert (w, h) == (4096, 4096)
    up_img = Image.open(BytesIO(up_bytes))
    assert up_img.size == (4096, 4096)


def test_api_error_mapping_400_vs_sanitized_500():
    client = TestClient(main.app)

    bad_b64_resp = client.post(
        "/api/separate-layers",
        json={"design_png_base64": "!!!not-base64!!!", "ink_colors": ["#F7F7F5"]},
    )
    assert bad_b64_resp.status_code == 400

    non_img_b64 = base64.b64encode(b"hello world").decode("ascii")
    non_img_resp = client.post(
        "/api/recolor-layer",
        json={
            "layer_png_base64": non_img_b64,
            "from_hex": "#F7F7F5",
            "to_hex": "#C81E1E",
        },
    )
    assert non_img_resp.status_code == 400

    with patch(
        "main.evaluate_design_prompt",
        side_effect=RuntimeError("https://internal.googleapis.com/projects/secret-proj-999"),
    ):
        err_resp = client.post(
            "/api/generate",
            json={"template_id": "retro-80s", "topic": "a cruising cassette tape"},
        )
    assert err_resp.status_code == 500
    assert "secret-proj-999" not in err_resp.text
    assert "googleapis.com" not in err_resp.text


def test_strict_pydantic_validation_rejects_bad_hex_size_and_ink_mismatch():
    client = TestClient(main.app)

    blank_hex_resp = client.post(
        "/api/separate-layers",
        json={"design_png_base64": "AAAA", "ink_colors": ["", "#C81E1E"]},
    )
    assert blank_hex_resp.status_code == 422

    bad_size_resp = client.post(
        "/api/generate",
        json={
            "template_id": "retro-80s",
            "topic": "a cruising cassette tape",
            "image_size": "8K",
        },
    )
    assert bad_size_resp.status_code == 422

    bad_upscale_resp = client.post(
        "/api/upscale-layers",
        json={
            "layers": [{"index": 0, "label": "Ink 1", "hex": "#F7F7F5", "png_base64": "AAAA"}],
            "target_size": "1K",
        },
    )
    assert bad_upscale_resp.status_code == 422

    mismatch_resp = client.post(
        "/api/generate",
        json={
            "template_id": "retro-80s",
            "topic": "a cruising cassette tape",
            "max_ink_colors": 2,
            "ink_colors": ["#F7F7F5", "#C81E1E", "#E8B923"],
        },
    )
    assert mismatch_resp.status_code == 422


def test_duplicate_ink_colors_are_deduped_without_empty_plate():
    assert _resolve_ink_colors(2, ["#c81e1e", "#C81E1E"]) == ["#C81E1E"]

    img = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 29, 29), fill=(247, 247, 245, 255))
    draw.rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))
    raw = _make_png_bytes(img)

    layers = separate_inks_by_color(raw, ["#F7F7F5", "#C81E1E", "#C81E1E"])
    assert [hx for hx, _ in layers] == ["#F7F7F5", "#C81E1E"]
    for _, png_bytes in layers:
        plate = Image.open(BytesIO(png_bytes))
        assert plate.getchannel("A").getextrema()[1] == 255

    b64 = base64.b64encode(raw).decode("ascii")
    with patch("tee_agent.image_service._build_image_client") as mock_client:
        single_res = separate_ink_layers(b64, ["#C81E1E", "#C81E1E"])
    mock_client.assert_not_called()
    assert single_res["method"] == "single_ink"
    assert len(single_res["layers"]) == 1


def test_chained_interaction_with_zero_images_retries_with_png_input():
    base_img = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base_img)
    draw.rectangle((0, 0, 29, 29), fill=(247, 247, 245, 255))
    draw.rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))
    base_b64 = base64.b64encode(_make_png_bytes(base_img)).decode("ascii")

    plate_a = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(plate_a).rectangle((0, 0, 29, 29), fill=(247, 247, 245, 255))
    plate_b = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(plate_b).rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))

    sep_client = MagicMock()
    sep_client.interactions.create.side_effect = [
        SimpleNamespace(id="int_empty_sep", outputs=[]),
        SimpleNamespace(
            id="int_retry_sep",
            outputs=[
                SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_a)).decode("ascii")),
                SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_b)).decode("ascii")),
            ],
        ),
    ]

    with patch("tee_agent.image_service._build_image_client", return_value=sep_client):
        sep_res = separate_ink_layers(base_b64, ["#F7F7F5", "#C81E1E"], interaction_id="int_gen")

    assert sep_res["method"] == "nb3_layer_decomposition"
    assert sep_res["previous_interaction_id_used"] is None
    assert sep_client.interactions.create.call_count == 2
    assert isinstance(sep_client.interactions.create.call_args_list[1].kwargs["input"], list)

    rec_out = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(rec_out).rectangle((0, 0, 29, 29), fill=(46, 134, 171, 255))
    rec_client = MagicMock()
    rec_client.interactions.create.side_effect = [
        SimpleNamespace(id="int_empty_rec", outputs=[]),
        SimpleNamespace(
            id="int_retry_rec",
            output_image=SimpleNamespace(data=base64.b64encode(_make_png_bytes(rec_out)).decode("ascii")),
        ),
    ]

    plate_a_b64 = base64.b64encode(_make_png_bytes(plate_a)).decode("ascii")
    with patch("tee_agent.image_service._build_image_client", return_value=rec_client):
        rec_res = recolor_ink_layer(
            layer_png_base64=plate_a_b64,
            from_hex="#F7F7F5",
            to_hex="#2E86AB",
            previous_interaction_id="int_prev_rec",
        )

    assert rec_res["interaction_id"] == "int_retry_rec"
    assert rec_client.interactions.create.call_count == 2
    assert isinstance(rec_client.interactions.create.call_args_list[1].kwargs["input"], list)


def test_recolor_snaps_pixels_to_exact_hex_and_supports_non_nb3_fallback():
    src_img = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(src_img).rectangle((15, 15, 45, 45), fill=(255, 255, 255, 255))
    src_b64 = base64.b64encode(_make_png_bytes(src_img)).decode("ascii")

    # Case 1: NB3 returns slightly off-shade RGB -> snapped to exact target HEX (46, 134, 171) while keeping alpha
    off_shade = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(off_shade).rectangle((15, 15, 45, 45), fill=(55, 120, 180, 200))
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = SimpleNamespace(
        id="int_snap",
        output_image=SimpleNamespace(data=base64.b64encode(_make_png_bytes(off_shade)).decode("ascii")),
    )

    with patch("tee_agent.image_service._build_image_client", return_value=fake_client):
        res_nb3 = recolor_ink_layer(
            layer_png_base64=src_b64,
            from_hex="#FFFFFF",
            to_hex="#2E86AB",
        )

    snapped = Image.open(BytesIO(base64.b64decode(res_nb3["layer_png_base64"])))
    assert snapped.getpixel((0, 0)) == (0, 0, 0, 0)
    assert snapped.getpixel((30, 30)) == (46, 134, 171, 200)

    # Case 2: non-NB3 IMAGE_MODEL_ID skips interactions API and performs flat spot fill
    non_nb3_settings = replace(get_settings(), image_model_id="gemini-2.5-flash-image")
    with (
        patch("tee_agent.image_service.get_settings", return_value=non_nb3_settings),
        patch("tee_agent.image_service._build_image_client") as mock_client,
    ):
        res_fb = recolor_ink_layer(
            layer_png_base64=src_b64,
            from_hex="#FFFFFF",
            to_hex="#2E86AB",
        )

    mock_client.assert_not_called()
    assert res_fb["interaction_id"] is None
    fb_img = Image.open(BytesIO(base64.b64decode(res_fb["layer_png_base64"])))
    assert fb_img.getpixel((0, 0)) == (0, 0, 0, 0)
    assert fb_img.getpixel((30, 30)) == (46, 134, 171, 255)


def test_separate_ink_layers_rejects_composite_or_incomplete_coverage():
    base_img = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base_img)
    draw.rectangle((0, 0, 29, 29), fill=(247, 247, 245, 255))
    draw.rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))
    base_b64 = base64.b64encode(_make_png_bytes(base_img)).decode("ascii")

    plate_a = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(plate_a).rectangle((0, 0, 29, 29), fill=(247, 247, 245, 255))
    plate_b = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(plate_b).rectangle((30, 0, 59, 29), fill=(200, 30, 30, 255))

    tiny_a = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(tiny_a).rectangle((0, 0, 9, 29), fill=(247, 247, 245, 255))
    tiny_b = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
    ImageDraw.Draw(tiny_b).rectangle((30, 0, 39, 29), fill=(200, 30, 30, 255))

    # Case 1: composite + 1 plate -> composite is rejected -> Pillow fallback
    client = MagicMock()
    client.interactions.create.return_value = SimpleNamespace(
        id="int_comp",
        outputs=[
            SimpleNamespace(type="image", data=base_b64),
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_a)).decode("ascii")),
        ],
    )
    with patch("tee_agent.image_service._build_image_client", return_value=client):
        res_comp = separate_ink_layers(base_b64, ["#F7F7F5", "#C81E1E"])
    assert res_comp["method"] == "color_separation_fallback"

    # Case 2: two tiny plates (<90% union coverage) -> Pillow fallback
    client.interactions.create.return_value = SimpleNamespace(
        id="int_tiny",
        outputs=[
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(tiny_a)).decode("ascii")),
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(tiny_b)).decode("ascii")),
        ],
    )
    with patch("tee_agent.image_service._build_image_client", return_value=client):
        res_tiny = separate_ink_layers(base_b64, ["#F7F7F5", "#C81E1E"])
    assert res_tiny["method"] == "color_separation_fallback"

    # Case 3: composite + both real plates -> composite is dropped and both plates succeed
    client.interactions.create.return_value = SimpleNamespace(
        id="int_comp_plus_two",
        outputs=[
            SimpleNamespace(type="image", data=base_b64),
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_a)).decode("ascii")),
            SimpleNamespace(type="image", data=base64.b64encode(_make_png_bytes(plate_b)).decode("ascii")),
        ],
    )
    with patch("tee_agent.image_service._build_image_client", return_value=client):
        res_ok = separate_ink_layers(base_b64, ["#F7F7F5", "#C81E1E"])
    assert res_ok["method"] == "nb3_layer_decomposition"


def test_validator_defensive_parsing_and_score_bounds():
    def _run_with_answers(answers_dict, topic):
        fake_client = MagicMock()
        fake_client.decisions.create.return_value = SimpleNamespace(answers=answers_dict)
        with patch("tee_agent.validator._build_decisions_client", return_value=fake_client):
            return evaluate_design_prompt(template_id="retro-80s", topic=topic)

    # Missing prompt_quality key and score=None should fall back cleanly without KeyError or TypeError
    missing_score = _run_with_answers(
        {
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.95),
            "safe_and_original": SimpleNamespace(noul=0.95),
        },
        "a vintage synthesizer floating in space",
    )
    assert missing_score.approved is True
    assert 1 <= missing_score.score <= 10

    null_score = _run_with_answers(
        {
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.95),
            "safe_and_original": SimpleNamespace(noul=0.95),
            "prompt_quality": SimpleNamespace(score=None),
        },
        "a glowing arcade cabinet on Mars",
    )
    assert null_score.approved is True
    assert 1 <= null_score.score <= 10

    # Missing noul safety key fails closed
    missing_safe = _run_with_answers(
        {
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.95),
            "prompt_quality": SimpleNamespace(score=3.0),
        },
        "a geometric phoenix over mountain ridges",
    )
    assert missing_safe.approved is False

    # 0-based rubric bounds: 0.0 -> 1, 4.0 -> 10
    low_bound = _run_with_answers(
        {
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.95),
            "safe_and_original": SimpleNamespace(noul=0.95),
            "prompt_quality": SimpleNamespace(score=0.0),
        },
        "a pixelated lighthouse in storm waves",
    )
    assert low_bound.score == 1

    high_bound = _run_with_answers(
        {
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.95),
            "safe_and_original": SimpleNamespace(noul=0.95),
            "prompt_quality": SimpleNamespace(score=4.0),
        },
        "a retro robot pouring morning espresso",
    )
    assert high_bound.score == 10


def test_deterministic_supports_unicode_and_cjk_prompts():
    assert run_deterministic_checks("woodblock-print", "サーフィンするレッサーパンダ", "") is None
    assert run_deterministic_checks("woodblock-print", "冲浪的小熊猫", "") is None
    assert run_deterministic_checks("retro-80s", "кот серфер на волне", "") is None

    too_short_cjk = run_deterministic_checks("woodblock-print", "猫", "")
    assert too_short_cjk is not None
    assert too_short_cjk.approved is False

    punct_only = run_deterministic_checks("retro-80s", "---", "")
    assert punct_only is not None
    assert punct_only.approved is False


def test_evaluate_design_prompt_lru_cache_deduplicates_validate_and_generate():
    fake_result = SimpleNamespace(
        answers={
            "has_visual_detail": SimpleNamespace(noul=0.95),
            "fits_apparel_print": SimpleNamespace(noul=0.92),
            "safe_and_original": SimpleNamespace(noul=0.99),
            "prompt_quality": SimpleNamespace(score=3.5),
        }
    )
    fake_client = MagicMock()
    fake_client.decisions.create.return_value = fake_result

    with patch("tee_agent.validator._build_decisions_client", return_value=fake_client):
        first = evaluate_design_prompt("retro-80s", "a neon cassette tape on a beach", "ANALOG", "halftone")
        second = evaluate_design_prompt("retro-80s", " a neon cassette tape on a beach ", "ANALOG", "halftone")
        assert fake_client.decisions.create.call_count == 1
        assert first.score == second.score

        # Mutating returned copy must not poison cached value
        first.issues.append("mutated")
        third = evaluate_design_prompt("retro-80s", "a neon cassette tape on a beach", "ANALOG", "halftone")
        assert third.issues == []
        assert fake_client.decisions.create.call_count == 1

        # Changing art_direction_notes produces a new Decision API evaluation
        evaluate_design_prompt("retro-80s", "a neon cassette tape on a beach", "ANALOG", "distressed print")
        assert fake_client.decisions.create.call_count == 2


def test_genai_client_routing_consistent_for_api_key_and_vertex():
    api_key_settings = Settings(
        project_id="",
        region="us-central1",
        decision_model_id="gemini-decision-1",
        gemini_api_key="key-123",
        agent_model_id="gemini-2.5-flash",
        image_model_id="gemini-2.5-flash-image",
        image_size="1K",
        image_native_rgba=True,
    )
    with (
        patch("tee_agent.config.get_settings", return_value=api_key_settings),
        patch("tee_agent.config.genai.Client") as mock_client,
    ):
        _build_decisions_client()
        _build_image_client(use_v1beta=False)

    assert mock_client.call_count == 2
    assert mock_client.call_args_list[0].kwargs == {
        "vertexai": False,
        "api_key": "key-123",
        "http_options": {"api_version": "v1beta"},
    }
    assert mock_client.call_args_list[1].kwargs == {
        "vertexai": False,
        "api_key": "key-123",
        "http_options": None,
    }

    vertex_settings = replace(api_key_settings, gemini_api_key="", project_id="demo-proj")
    with (
        patch("tee_agent.config.get_settings", return_value=vertex_settings),
        patch("tee_agent.config.genai.Client") as mock_client,
    ):
        _build_decisions_client()
        _build_image_client(use_v1beta=True)

    assert mock_client.call_count == 2
    for call in mock_client.call_args_list:
        assert call.kwargs == {
            "vertexai": True,
            "project": "demo-proj",
            "location": "us-central1",
            "http_options": {"api_version": "v1beta"},
        }
