"""Settings, read from the environment (or a local .env file).

All personal data lives in one folder outside this repository, the vault,
chosen with KOS_VAULT_ROOT. Without it the app uses data/, which git ignores.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    vault: Path
    password: str
    secure_cookies: bool = True
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    reader_model: str = "claude-sonnet-5-6"
    video_model: str = "gemini-3.8-flash"
    summary_language: str = "English"


def load_settings() -> Settings:
    load_dotenv(REPO_ROOT / ".env")
    env = os.environ.get
    return Settings(
        vault=Path(env("KOS_VAULT_ROOT") or REPO_ROOT / "data").resolve(),
        password=env("APP_PASSWORD", ""),
        secure_cookies=env("APP_INSECURE_COOKIES", "") != "1",
        anthropic_api_key=env("ANTHROPIC_API_KEY", ""),
        gemini_api_key=env("GEMINI_API_KEY", ""),
        reader_model=env("READER_MODEL") or Settings.reader_model,
        video_model=env("VIDEO_MODEL") or Settings.video_model,
        summary_language=env("SUMMARY_LANGUAGE") or Settings.summary_language,
    )
