"""Shared CLI and Python API defaults, relative to the working directory."""

from pathlib import Path
from typing import Literal

from .languages import LANGUAGES, language_code

ANKI_URL = "http://localhost:8765"
DATA_DIR = Path("data")
BACKUPS_DIR = DATA_DIR / "shared" / "backups"


def output_directory(
    language: str,
    kind: Literal["vocabulary", "reports"],
    override: str | Path | None = None,
) -> Path:
    """Resolve a language's default folder, preserving explicit user paths."""
    if override is not None:
        return Path(override)
    return DATA_DIR / LANGUAGES[language_code(language)].name / kind
