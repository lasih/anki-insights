from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any


def now_ts() -> str:
    """Return a timestamp string with microsecond precision to avoid collisions."""
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")


def save_json(path: str, data: Any) -> None:
    """Atomically write UTF-8 JSON, preserving the previous file on failure."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def search_term(kind: str, value: str) -> str:
    """Quote a literal deck/tag value for Anki's search language."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("*", "\\*").replace("_", "\\_")
    return f'{kind}:"{escaped}"'


def safe_filename(value: str) -> str:
    """Make a portable single path component from a display name."""
    import re

    return re.sub(r"[^\w.-]+", "_", value, flags=re.UNICODE).strip("._") or "deck"


def ensure_dir(path: str) -> None:
    """Create ``path`` (and parents) if it does not already exist."""
    Path(path).mkdir(parents=True, exist_ok=True)
