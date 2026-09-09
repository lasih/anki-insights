from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import fields, is_dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any, TextIO, TypeVar, cast


def now_ts() -> str:
    """Return a timestamp string with microsecond precision to avoid collisions."""
    return datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%f")


@contextmanager
def atomic_text(path: str | Path, *, newline: str | None = None) -> Iterator[TextIO]:
    """Replace one file after a successful, flushed write on the same filesystem."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline=newline,
            dir=destination.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            yield cast(TextIO, handle)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def json_default(value: Any) -> Any:
    """Encode dataclasses without recursively copying their object graph."""
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"Not JSON serializable: {type(value).__name__}")


def save_json(path: str | Path, data: Any) -> None:
    """Atomically write UTF-8 JSON, preserving the previous file on failure."""
    with atomic_text(path) as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, default=json_default)
        handle.write("\n")


def search_term(kind: str, value: str) -> str:
    """Quote a literal deck/tag value for Anki's search language."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("*", "\\*").replace("_", "\\_")
    return f'{kind}:"{escaped}"'


def safe_filename(value: str) -> str:
    """Make a portable single path component from a display name."""
    return re.sub(r"[^\w.-]+", "_", value, flags=re.UNICODE).strip("._") or "deck"


T = TypeVar("T")


def batches(items: Iterable[T], size: int) -> Iterator[list[T]]:
    """Yield ``size``-sized chunks from ``items`` without materializing input."""
    if size < 1:
        raise ValueError("batch size must be positive")
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch
