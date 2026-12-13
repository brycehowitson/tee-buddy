"""Google ADK Agent definition for Tee-Buddy."""

from __future__ import annotations

from google.adk.agents import LlmAgent

from .config import get_settings
from .image_service import generate_rgba_design
from .templates import get_template, list_templates
from .validator import evaluate_design_prompt


def get_template_details(template_id: str) -> dict:
    """Look up style guidelines, typography rules, and recommended shirt colors for a template.

    Args:
        template_id: Template identifier (e.g., 'retro-80s', 'minimalist-line', 'vintage-varsity').
    """
    template = get_template(template_id)
    if template is None:
        return {
            "status": "error",
            "message": f"Unknown template '{template_id}'.",
            "available_templates": [t["id"] for t in list_templates()],
        }
    return {
        "status": "ok",
        "id": template.id,
        "name": template.name,
        "style_prompt": template.style_prompt,
        "typography_style": template.typography_style,
        "recommended_shirts": list(template.recommended_shirts),
    }


def validate_design_prompt(
    template_id: str,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
) -> dict:
    """Run the fast Gemini Flash-Lite decision gate before spending credits on image generation.

    Args:
        template_id: The selected design template ID.
        topic: The user's visual description or topic for the t-shirt artwork.
        shirt_text: Optional short text to include on the t-shirt graphic.
        art_direction_notes: Optional extra art direction passed to image generation.
    """
    decision = evaluate_design_prompt(
        template_id=template_id,
        topic=topic,
        shirt_text=shirt_text,
        art_direction_notes=art_direction_notes,
    )
    return decision.model_dump()


def create_tshirt_design(
    template_id: str,
    topic: str,
    shirt_text: str = "",
    art_direction_notes: str = "",
    max_ink_colors: int = 2,
    ink_colors: list[str] | None = None,
) -> dict:
    """Generate a transparent RGBA t-shirt design graphic using Vertex AI Model Garden.

    Always call validate_design_prompt first and only invoke this tool when approved is True.

    Args:
        template_id: The selected design template ID.
        topic: Concrete visual subject description.
        shirt_text: Optional concise text to render on the shirt.
        art_direction_notes: Optional brief composition/color notes from the design director.
        max_ink_colors: Number of flat spot ink colors (1, 2, or 3).
        ink_colors: Optional list of hex color codes for the spot inks.
    """
    result = generate_rgba_design(
        template_id=template_id,
        topic=topic,
        shirt_text=shirt_text,
        art_direction_notes=art_direction_notes,
        max_ink_colors=max_ink_colors,
        ink_colors=ink_colors,
    )
    return {
        "status": "ok",
        "width": result["width"],
        "height": result["height"],
        "native_rgba_used": result["native_rgba_used"],
        "model_used": result["model_used"],
        "prompt_used": result["prompt_used"],
        # Keep the raw base64 payload concise in LLM tool traces; the FastAPI endpoint returns it directly.
        "design_png_base64_length": len(result["design_png_base64"]),
    }


def build_root_agent() -> LlmAgent:
    settings = get_settings()
    return LlmAgent(
        name="tee_buddy_director",
        model=settings.agent_model_id,
        description="A t-shirt art director agent that validates prompts and generates print-ready RGBA graphics.",
        instruction=(
            "You are Tee-Buddy, a helpful apparel art director powered by Google Cloud Vertex AI. "
            "When a user asks to create a t-shirt design:\n"
            "1. Call `get_template_details` to understand the chosen style.\n"
            "2. ALWAYS call `validate_design_prompt` BEFORE generating any image.\n"
            "3. If `approved` is false, DO NOT call `create_tshirt_design`. Instead, explain the issues "
            "clearly and offer the suggested improved topic/text.\n"
            "4. If `approved` is true, call `create_tshirt_design` with concise art_direction_notes "
            "that enhance composition and printability, then summarize the result for the user."
        ),
        tools=[get_template_details, validate_design_prompt, create_tshirt_design],
    )


root_agent = build_root_agent()
