"""Named, read-only analysis profiles in standard-library TOML."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .utils import safe_filename


@dataclass(frozen=True)
class Profile:
    name: str
    deck: str
    input_path: Path | None
    language: str
    field: str
    back_field: str
    reference: Path | None
    output_dir: Path
    max_words: int
    anki_url: str


def load_profiles(path: str | Path) -> list[Profile]:
    """Load profiles; resolve relative paths against the configuration file."""
    path = Path(path).resolve()
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    if (
        set(data) != {"profiles"}
        or not isinstance(data["profiles"], dict)
        or not data["profiles"]
    ):
        raise ValueError("Configuration must contain named [profiles.NAME] tables")
    result = []
    allowed = {
        "deck",
        "input",
        "language",
        "field",
        "back_field",
        "reference",
        "output_dir",
        "max_words",
        "anki_url",
    }
    for name, settings in data["profiles"].items():
        if not isinstance(settings, dict) or set(settings) - allowed:
            raise ValueError(f"Profile {name}: invalid settings or unknown keys")
        if any(not isinstance(v, str) for k, v in settings.items() if k != "max_words"):
            raise ValueError(
                f"Profile {name}: settings other than max_words must be strings"
            )
        maximum = settings.get("max_words", 20)
        if type(maximum) is not int or maximum < 1:
            raise ValueError(f"Profile {name}: max_words must be a positive integer")
        if bool(settings.get("deck")) == bool(settings.get("input")):
            raise ValueError(f"Profile {name}: choose exactly one of deck or input")
        result.append(
            Profile(
                name=name,
                deck=settings.get("deck", ""),
                input_path=path.parent / settings["input"]
                if settings.get("input")
                else None,
                language=settings.get("language", "en"),
                field=settings.get("field", "Front"),
                back_field=settings.get("back_field", "Back"),
                reference=path.parent / settings["reference"]
                if settings.get("reference")
                else None,
                output_dir=path.parent
                / settings.get("output_dir", f"reports/{safe_filename(name)}"),
                max_words=maximum,
                anki_url=settings.get("anki_url", "http://localhost:8765"),
            )
        )
    outputs = [p.output_dir.resolve() for p in result]
    if len(set(outputs)) != len(outputs):
        raise ValueError("Profiles must use distinct output directories")
    return result
