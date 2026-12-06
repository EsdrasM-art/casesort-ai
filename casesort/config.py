"""Runtime settings, read from environment variables (see .env.example)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database: str
    upload_dir: str
    extractor: str          # "offline" (default) or "claude"
    anthropic_api_key: str
    anthropic_model: str
    secret_key: str


def load_settings() -> Settings:
    return Settings(
        database=os.environ.get("CASESORT_DB", "instance/casesort.db"),
        upload_dir=os.environ.get("CASESORT_UPLOADS", "instance/uploads"),
        extractor=os.environ.get("CASESORT_EXTRACTOR", "offline").lower(),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        anthropic_model=os.environ.get("CASESORT_MODEL", "claude-haiku-5-5"),
        secret_key=os.environ.get("CASESORT_SECRET_KEY", "dev-only-change-me"),
    )
