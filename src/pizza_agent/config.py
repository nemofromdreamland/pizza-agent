"""Read settings from `.env` (section 5.6). Secrets are never printed."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = field(repr=False)  # repr=False: never shows up in logs/tracebacks
    groq_base_url: str
    groq_model: str
    quickpizza_url: str
    quickpizza_token: str = field(repr=False)


def load_settings(env_file: str = ".env") -> Settings:
    load_dotenv(env_file)
    missing = [k for k in ("GROQ_API_KEY", "GROQ_MODEL", "QUICKPIZZA_TOKEN") if not os.getenv(k)]
    if missing:
        raise RuntimeError(f"missing settings in {env_file}: {', '.join(missing)}")
    return Settings(
        groq_api_key=os.environ["GROQ_API_KEY"],
        groq_base_url=os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        groq_model=os.environ["GROQ_MODEL"],
        quickpizza_url=os.getenv("QUICKPIZZA_URL", "http://localhost:3333"),
        quickpizza_token=os.environ["QUICKPIZZA_TOKEN"],
    )
