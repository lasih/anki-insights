"""Shared CLI and Python API defaults, relative to the working directory."""

from pathlib import Path
from typing import Literal

from .tokenizers import language_code

ANKI_URL = "http://localhost:8765"
DATA_DIR = Path("data")
BACKUPS_DIR = DATA_DIR / "shared" / "backups"
_LANGUAGE_FOLDERS = {
    "en": "english",
    "id": "indonesian",
    "zh": "mandarin",
    "fr": "french",
    "es": "spanish",
    "ja": "japanese",
    "vi": "vietnamese",
}


def output_directory(
    language: str,
    kind: Literal["vocabulary", "reports"],
    override: str | Path | None = None,
) -> Path:
    """Resolve a language's default folder, preserving explicit user paths."""
    if override is not None:
        return Path(override)
    return DATA_DIR / _LANGUAGE_FOLDERS[language_code(language)] / kind
