"""Configuration loader for Tee-Buddy backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Local dev reads .env; Cloud Run injects GEMINI_API_KEY via Secret Manager env vars (override=False keeps injected secrets intact)
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_ROOT_ENV, override=False)


@dataclass(frozen=True)
class Settings:
    project_id: str
    region: str
    decision_model_id: str
    gemini_api_key: str
    agent_model_id: str
    image_model_id: str
    image_size: str
    image_native_rgba: bool


def get_settings() -> Settings:
    return Settings(
        project_id=os.getenv("GOOGLE_CLOUD_PROJECT", ""),
        region=os.getenv("GOOGLE_CLOUD_REGION", "us-central1"),
        decision_model_id=os.getenv("DECISION_MODEL_ID", "gemini-decision-1"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        agent_model_id=os.getenv("AGENT_MODEL_ID", "gemini-2.5-flash"),
        image_model_id=os.getenv("IMAGE_MODEL_ID", "gemini-nano-banana-3"),
        image_size=os.getenv("IMAGE_SIZE", "1K"),
        image_native_rgba=os.getenv("IMAGE_NATIVE_RGBA", "true").lower() in ("1", "true", "yes"),
    )
