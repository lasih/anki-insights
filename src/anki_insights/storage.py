"""Shared local-file operations, independent of Anki analysis workflows."""

import csv
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from itertools import islice
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO

from .iterables import unique, validate_limit


def save_csv(
    rows: Iterable[Mapping[str, object]], path: str | Path, columns: Sequence[str]
) -> None:
    with atomic_text(path) as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def word_lines(words: Iterable[str]) -> Iterator[str]:
    for word in unique(words):
        if not word or word != word.strip() or "\n" in word or "\r" in word:
            raise ValueError("Each word must be non-empty and occupy one line")
        yield word + "\n"


def save_words(words: Iterable[str], path: str | Path) -> None:
    """Atomically save distinct words in their supplied order."""
    with atomic_text(path) as handle:
        handle.writelines(word_lines(words))


def load_words(path: str | Path, *, limit: int | None = None) -> list[str]:
    """Read distinct words without retokenizing already segmented entries."""
    validate_limit(limit)
    with Path(path).open(encoding="utf-8-sig") as handle:
        words = unique(word for line in handle if (word := line.strip()))
        return list(islice(words, limit))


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
