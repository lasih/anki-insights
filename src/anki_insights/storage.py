"""Shared local-file operations, independent of Anki analysis workflows."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO


@contextmanager
def atomic_text(path: str | Path) -> Iterator[IO[str]]:
    """Replace a local output only after its complete contents have been written."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        dir=output_path.parent,
        prefix=f".{output_path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temporary_path = Path(temporary.name)
    try:
        with temporary as handle:
            yield handle.file
        temporary_path.replace(output_path)
    finally:
        temporary_path.unlink(missing_ok=True)
