from __future__ import annotations

import csv
import json
import logging
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO, TypedDict

from .anki import AnkiClient, AnkiField, AnkiNote, batches, deck_query
from .text import field_value, normalize_whitespace, strip_html
from .tokenizers import BatchTokenizer, Tokenizer

__all__ = [
    "AnkiField",
    "AnkiNote",
    "AnalysisResult",
    "DedupConfig",
    "Deduplicator",
    "ReportRow",
    "dedup_texts",
    "export_csv",
    "run_deduplication",
]

logger = logging.getLogger(__name__)


class ReportRow(TypedDict):
    order: int
    note_id: int
    status: str
    text: str
    tokens: str
    new_tokens: str


@dataclass(frozen=True)
class DedupConfig:
    anki_url: str
    deck_name: str
    front_field: str
    export_csv_path: str
    tag_duplicates: bool = True
    duplicate_tag: str = "token_duplicate"
    token_cache_path: str | None = None


@dataclass(frozen=True)
class AnalysisResult:
    keep_ids: list[int]
    duplicate_ids: list[int]
    rows: list[ReportRow]
    seen_tokens: set[str]


class Deduplicator:
    def __init__(self, tokenizer: Tokenizer, front_field: str = "Front") -> None:
        self._tokenizer = tokenizer
        self._front_field = front_field

    def _extract_text(self, note: AnkiNote) -> str:
        return normalize_whitespace(strip_html(field_value(note, self._front_field)))

    def _tokenized_notes(
        self, notes: Iterable[AnkiNote]
    ) -> Iterator[tuple[int, str, set[str]]]:
        if isinstance(self._tokenizer, BatchTokenizer):
            for batch in batches(notes, 256):
                texts = [self._extract_text(note) for note in batch]
                tokens = self._tokenizer.tokenize_many(texts)
                for note, text, words in zip(batch, texts, tokens, strict=True):
                    yield note["noteId"], text, words if text else set()
        else:
            for note in notes:
                text = self._extract_text(note)
                yield (
                    note["noteId"],
                    text,
                    self._tokenizer.tokenize(text) if text else set(),
                )

    def analyze(
        self, notes: Iterable[AnkiNote], initial_seen: set[str] | None = None
    ) -> AnalysisResult:
        seen: set[str] = set(initial_seen or set())
        keep_ids: list[int] = []
        duplicate_ids: list[int] = []
        rows: list[ReportRow] = []

        for order, (note_id, text, tokens) in enumerate(
            self._tokenized_notes(notes), start=1
        ):
            new_tokens = tokens - seen

            if new_tokens:
                keep_ids.append(note_id)
                seen.update(tokens)
                status = "KEEP"
            else:
                duplicate_ids.append(note_id)
                status = "DUPLICATE" if text else "EMPTY"

            rows.append(
                {
                    "order": order,
                    "note_id": note_id,
                    "status": status,
                    "text": text,
                    "tokens": " | ".join(sorted(tokens)),
                    "new_tokens": " | ".join(sorted(new_tokens)),
                }
            )

        return AnalysisResult(keep_ids, duplicate_ids, rows, seen)


@contextmanager
def _atomic_text(path: str | Path) -> Iterator[IO[str]]:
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


def export_csv(rows: Iterable[ReportRow], path: str) -> None:
    with _atomic_text(path) as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=["order", "note_id", "status", "text", "tokens", "new_tokens"],
        )
        writer.writeheader()
        writer.writerows(rows)


def dedup_texts(texts: Iterable[str], tokenizer: Tokenizer) -> AnalysisResult:
    """Analyze plain text using one-based IDs, without connecting to Anki."""
    notes: Iterable[AnkiNote] = (
        {"noteId": i, "fields": {"Front": {"value": text}}}
        for i, text in enumerate(texts, start=1)
    )
    return Deduplicator(tokenizer).analyze(notes)


def run_deduplication(
    config: DedupConfig,
    tokenizer: Tokenizer,
    *,
    client: AnkiClient | None = None,
) -> AnalysisResult:
    client = client if client is not None else AnkiClient(config.anki_url)
    cache = Path(config.token_cache_path) if config.token_cache_path else None
    initial_seen: set[str] = set()
    if cache and cache.exists():
        try:
            cached = json.loads(cache.read_text(encoding="utf-8"))
            if not isinstance(cached, list) or not all(
                isinstance(t, str) for t in cached
            ):
                raise ValueError("expected a JSON list of tokens")
            initial_seen = set(cached)
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring unreadable token cache %s: %s", cache, exc)

    notes = client.iter_notes(client.find_notes(deck_query(config.deck_name)))
    result = Deduplicator(tokenizer, config.front_field).analyze(notes, initial_seen)
    export_csv(result.rows, config.export_csv_path)
    if config.tag_duplicates:
        client.add_tags(result.duplicate_ids, config.duplicate_tag)
    if cache:
        with _atomic_text(cache) as handle:
            json.dump(sorted(result.seen_tokens), handle, ensure_ascii=False)
    logger.info(
        "Deck: %s Keep: %d Duplicate: %d CSV: %s",
        config.deck_name,
        len(result.keep_ids),
        len(result.duplicate_ids),
        config.export_csv_path,
    )
    return result
