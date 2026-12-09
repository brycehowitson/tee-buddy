"""Unit tests for Tee-Buddy templates, deterministic + Gemini Decision 1 validator, and RGBA image utilities."""

from __future__ import annotations

import sys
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
    assert "#f8fafc, #f97316" in spot_prompt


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
