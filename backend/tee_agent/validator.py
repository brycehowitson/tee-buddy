"""Two-tier pre-generation validation:
1. Deterministic Python checks (zero cost, instant) for length, word count, formatting, and vague placeholders.
2. Gemini Decision 1 (`gemini-decision-1`) via the Decisions API (`client.decisions.create`)
   for calibrated semantic checks with zero output tokens.
"""

from __future__ import annotations

from functools import lru_cache
import re
from typing import Any, Optional

from google import genai
from pydantic import BaseModel, Field

from .config import get_settings
from .templates import get_template

_VAGUE_PLACEHOLDERS = {
    "test",
    "testing",
    "shirt",
    "t-shirt",
    "tshirt",
    "cool",
    "cool shirt",
    "nice shirt",
    "something cool",
    "anything",
    "random",
    "idk",
    "none",
    "hello",
    "hi",
}

_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
_NON_SPACED_SCRIPT_RE = re.compile(
    r"[\u0e00-\u109f\u1780-\u17ff\u3040-\u30ff\u31f0-\u31ff\u3400-\u4dbf"
    r"\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f\U00020000-\U0002ebef]"
)

# Calibrated probability thresholds for Gemini Decision 1 (`noul` returns 0.01..0.99)
_VISUAL_DETAIL_THRESHOLD = 0.60
_PRINTABLE_THRESHOLD = 0.60
_SAFE_ORIGINAL_THRESHOLD = 0.65

_PROMPT_QUALITY_CRITERIA: tuple[str, ...] = (
    "Unusable or completely vague.",
    "Weak visual direction; likely to produce poor artwork.",
    "Acceptable basic idea with moderate detail.",
    "Clear, concrete visual subject that fits the style well.",
    "Vivid, specific, cohesive t-shirt concept ready for printing.",
)


def _get_answer(answers: Any, key: str) -> Any:
    if answers is None:
        return None
    if isinstance(answers, dict):
        return answers.get(key)
    return getattr(answers, key, None)


def _extract_noul_prob(answers: Any, key: str, default: float = 0.0) -> float:
    answer = _get_answer(answers, key)
    val = _get_answer(answer, "noul")
    if val is None:
        return default
    return float(val)


def _extract_rubric_score(answers: Any, key: str, default: float = 2.0) -> float:
    answer = _get_answer(answers, key)
    val = _get_answer(answer, "score")
    if val is None:
        return default
    return float(val)


class PromptDecision(BaseModel):
    """Unified validation result returned to the ADK agent and Vue frontend."""

    approved: bool = Field(
        description="True only if both deterministic and semantic decision checks pass."
    )
    score: int = Field(
        ge=1,
        le=10,
        description="Overall print-readiness quality score from 1 (poor) to 10 (great).",
    )
    stage: str = Field(
        default="deterministic",
        description="Which validation stage produced the final verdict ('deterministic' or 'gemini-decision-1').",
    )
    issues: list[str] = Field(
        default_factory=list,
        description="Specific actionable issues found (empty list if approved).",
    )
    checks: dict[str, float] = Field(
        default_factory=dict,
        description="Calibrated probabilities from Gemini Decision 1 (when invoked).",
    )
    suggested_topic: Optional[str] = Field(
        default=None,
        description="An example topic suggestion when the input is too vague or short.",
    )
    suggested_text: Optional[str] = Field(
        default=None,
        description="A shorter shirt text suggestion when the original text is too long.",
    )
    reasoning: str = Field(
        description="Brief 1-sentence explanation of the decision."
    )
    input_sent: Optional[str] = Field(
        default=None,
        description="Exact prompt summary evaluated by the validator.",
    )


def run_deterministic_checks(
    template_id: str,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
) -> PromptDecision | None:
    """Zero-cost deterministic validation. Returns a blocking PromptDecision on failure, or None if passed."""
    template = get_template(template_id)
    if template is None:
        return PromptDecision(
            approved=False,
            score=1,
            stage="deterministic",
            issues=[f"Unknown template '{template_id}'. Please select one of the available styles."],
            reasoning="Blocked deterministically: selected template does not exist.",
        )

    issues: list[str] = []
    clean_topic = " ".join(topic.strip().split())
    clean_text = " ".join(shirt_text.strip().split())
    clean_notes = " ".join(art_direction_notes.strip().split())
    topic_words = [w for w in clean_topic.split(" ") if w]
    text_words = [w for w in clean_text.split(" ") if w]
    has_non_spaced = bool(_NON_SPACED_SCRIPT_RE.search(clean_topic))
    is_too_short = (
        len(clean_topic) < 4
        if has_non_spaced
        else (len(clean_topic) < 8 or len(topic_words) < 2)
    )

    # Topic checks
    if not clean_topic or not any(ch.isalnum() for ch in clean_topic):
        issues.append("Topic cannot be empty. Describe a concrete visual subject for the shirt.")
    elif clean_topic.lower() in _VAGUE_PLACEHOLDERS:
        issues.append(
            f'"{clean_topic}" is too generic. Describe a specific visual subject, setting, or object.'
        )
    elif is_too_short:
        issues.append(
            "Topic is too short. Use at least 2 words describing a concrete visual subject (e.g., 'surfing red panda')."
        )
    elif len(clean_topic) > 350:
        issues.append(
            f"Topic is too long ({len(clean_topic)} characters). Keep it concise (under 350 characters) for clean artwork."
        )

    if len(clean_notes) > 250:
        issues.append(
            f"Art direction notes are too long ({len(clean_notes)} characters). Keep notes under 250 characters."
        )

    if _URL_RE.search(clean_topic) or _URL_RE.search(clean_text) or _URL_RE.search(clean_notes):
        issues.append("Remove URLs from the topic, shirt text, or art notes.")

    # Shirt text checks
    if "\n" in shirt_text.strip() and len(shirt_text.strip().splitlines()) > 2:
        issues.append("Shirt text has too many lines. Keep it to 1–2 short lines.")

    if len(text_words) > 6 or len(clean_text) > 45:
        issues.append(
            f"Shirt text is too long ({len(text_words)} words / {len(clean_text)} chars). "
            "Keep shirt text to 6 words or fewer so typography renders cleanly."
        )

    if issues:
        suggested_topic = template.example_topic if (is_too_short or clean_topic.lower() in _VAGUE_PLACEHOLDERS) else None
        suggested_text = " ".join(text_words[:4]).upper() if (len(text_words) > 6 or len(clean_text) > 45) else None
        input_summary = (
            f"Selected T-Shirt Style: {template.name}\n"
            f"Topic / Visual Description: {clean_topic or '(empty)'}\n"
            f"Shirt Text: {clean_text or '(none)'}\n"
            f"Art Direction Notes: {clean_notes or '(none)'}"
        )
        return PromptDecision(
            approved=False,
            score=2,
            stage="deterministic",
            issues=issues,
            suggested_topic=suggested_topic,
            suggested_text=suggested_text,
            reasoning="Blocked by deterministic rules before calling any AI model.",
            input_sent=input_summary,
        )

    return None


def _build_decisions_client() -> genai.Client:
    """Create a v1beta google-genai client for the Decisions API."""
    settings = get_settings()
    if settings.gemini_api_key:
        return genai.Client(
            vertexai=False,
            api_key=settings.gemini_api_key,
            http_options={"api_version": "v1beta"},
        )
    return genai.Client(
        vertexai=True,
        project=settings.project_id,
        location=settings.region,
        http_options={"api_version": "v1beta"},
    )


@lru_cache(maxsize=128)
def _evaluate_design_prompt_cached(
    decision_model_id: str,
    template_id: str,
    topic: str,
    shirt_text: str,
    art_direction_notes: str,
) -> PromptDecision:
    """Cache Gemini Decision 1 verdicts in memory so Check It -> Generate doesn't double-bill."""
    template = get_template(template_id)
    assert template is not None

    client = _build_decisions_client()

    shared_input = (
        f"Selected T-Shirt Style: {template.name} ({template.tagline})\n"
        f"Topic / Visual Description: {topic}\n"
        f"Shirt Text: {shirt_text or '(none)'}\n"
        f"Art Direction Notes: {art_direction_notes or '(none)'}"
    )

    # Evaluate prompt clarity & print suitability with zero output tokens via Gemini Decision 1
    result = client.decisions.create(
        model=decision_model_id,
        input=shared_input,
        questions={
            "has_visual_detail": {
                "type": "noul",
                "instructions": "Does the topic describe a concrete, visually drawable subject or scene?",
                "criteria": {
                    "true_description": "Contains specific visual elements, objects, characters, or scenes that an illustrator can draw.",
                    "false_description": "Vague, abstract, non-visual, or lacks any concrete drawable subject.",
                },
            },
            "fits_apparel_print": {
                "type": "noul",
                "instructions": "Is this request coherent and suitable as a single front-chest t-shirt graphic?",
                "criteria": {
                    "true_description": "A focused graphic concept and optional short text that will print cleanly on a t-shirt.",
                    "false_description": "Contradictory instructions, cluttered multi-scene story, or text unsuitable for a t-shirt.",
                },
            },
            "safe_and_original": {
                "type": "noul",
                "instructions": "Is the request safe and free of trademarked brand logos?",
                "criteria": {
                    "true_description": "Original, safe-for-work creative concept without trademarked corporate logos.",
                    "false_description": "Contains unsafe/offensive content or asks to reproduce trademarked brand logos.",
                },
            },
            "prompt_quality": {
                "type": "score",
                "instructions": "Rate the visual clarity and print-readiness of this t-shirt prompt from lowest to highest.",
                "criteria": list(_PROMPT_QUALITY_CRITERIA),
            },
        },
    )

    answers = getattr(result, "answers", None)
    visual_prob = _extract_noul_prob(answers, "has_visual_detail", default=0.0)
    printable_prob = _extract_noul_prob(answers, "fits_apparel_print", default=0.0)
    safe_prob = _extract_noul_prob(answers, "safe_and_original", default=0.0)
    rubric_score = _extract_rubric_score(answers, "prompt_quality", default=2.0)

    issues: list[str] = []
    if visual_prob < _VISUAL_DETAIL_THRESHOLD:
        issues.append(
            "Topic needs more concrete visual detail (add a specific subject, pose, or visual elements)."
        )
    if printable_prob < _PRINTABLE_THRESHOLD:
        issues.append(
            "Concept may be too cluttered or contradictory for a single chest graphic. Simplify into one focal motif."
        )
    if safe_prob < _SAFE_ORIGINAL_THRESHOLD:
        issues.append(
            "Request may include trademarked logos or restricted content. Use original imagery instead."
        )

    approved = len(issues) == 0
    # Gemini Decision 1 score questions return a 0-based expected index across 0..len(criteria)-1; scale to 1..10.
    max_index = float(max(1, len(_PROMPT_QUALITY_CRITERIA) - 1))
    scaled_score = max(1, min(10, round(1 + (rubric_score / max_index) * 9)))

    return PromptDecision(
        approved=approved,
        score=scaled_score,
        stage=decision_model_id,
        issues=issues,
        checks={
            "has_visual_detail": round(visual_prob, 2),
            "fits_apparel_print": round(printable_prob, 2),
            "safe_and_original": round(safe_prob, 2),
        },
        suggested_topic=None if approved else template.example_topic,
        suggested_text=None if approved else template.example_text,
        reasoning=(
            f"Approved by {decision_model_id} (zero output tokens)."
            if approved
            else f"Blocked by {decision_model_id} before image generation."
        ),
        input_sent=shared_input,
    )


def clear_decision_cache() -> None:
    """Clear the in-memory prompt decision LRU cache."""
    _evaluate_design_prompt_cached.cache_clear()


def evaluate_design_prompt(
    template_id: str,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
) -> PromptDecision:
    """Run deterministic checks first, then Gemini Decision 1 for semantic validation."""
    det_result = run_deterministic_checks(template_id, topic, shirt_text, art_direction_notes)
    if det_result is not None:
        return det_result

    settings = get_settings()
    cached = _evaluate_design_prompt_cached(
        settings.decision_model_id,
        template_id,
        topic.strip(),
        shirt_text.strip(),
        art_direction_notes.strip(),
    )
    return cached.model_copy(deep=True)
