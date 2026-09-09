from __future__ import annotations

import csv
import json
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from anki_insights.anki import AnkiClient
from anki_insights.core.collection import validated_notes
from anki_insights.core.html_utils import normalize_whitespace, strip_html
from anki_insights.core.models import AnkiField, AnkiNote, field_value
from anki_insights.core.ports import DedupGateway
from anki_insights.tokenizers import Tokenizer
from anki_insights.tokenizers.batching import CachedTokenizer
from anki_insights.utils import atomic_text, save_json, search_term

logger = logging.getLogger(__name__)


class ReportRow(TypedDict):
    """A single row in the deduplication CSV report."""

    order: int
    note_id: int
    status: str
    text: str
    tokens: str
    new_tokens: str


@dataclass(frozen=True)
class DedupConfig:
    """Configuration for a deduplication run."""

    anki_url: str
    deck_name: str
    front_field: str
    export_csv_path: str
    tag_duplicates: bool = True
    duplicate_tag: str = "token_duplicate"
    token_cache_path: str | None = None
    dry_run: bool = False


@dataclass(frozen=True)
class AnalysisResult:
    """Result of a deduplication analysis."""

    keep_ids: list[int]
    duplicate_ids: list[int]
    rows: list[ReportRow]
    seen_tokens: set[str]


def _escape_csv_field(value: str) -> str:
    """Escape a field to prevent CSV formula injection (e.g. =, +, -, @)."""
    if value and (
        value[0] in {"\t", "\r", "\n"}
        or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


@dataclass(frozen=True)
class DedupSummary:
    """Counts for consumed rows, with no retained note text or ID lists."""

    total: int
    kept: int
    duplicates: int
    empty: int
    vocabulary_size: int


class DeduplicationStream(Iterator[ReportRow]):
    """One-pass analysis state. Memory grows with vocabulary, not note count.

    The tokenizer is wrapped in a bounded per-stream cache so identical card
    text is tokenized once; eviction is LRU and results are unchanged.
    """

    def __init__(
        self,
        notes: Iterable[AnkiNote],
        tokenizer: Tokenizer,
        front_field: str,
        initial_seen: set[str] | None = None,
    ) -> None:
        self._notes = iter(notes)
        self._tokenizer: Tokenizer = (
            tokenizer
            if isinstance(tokenizer, CachedTokenizer)
            else CachedTokenizer(tokenizer)
        )
        self._front_field = front_field
        self.seen_tokens = set(initial_seen or ())
        self._total = self._kept = self._empty = 0

    def __iter__(self) -> DeduplicationStream:
        return self

    def __next__(self) -> ReportRow:
        note = next(self._notes)
        text = normalize_whitespace(strip_html(field_value(note, self._front_field)))
        tokens = self._tokenizer.tokenize(text) if text else set()
        new_tokens = tokens - self.seen_tokens
        status = "EMPTY" if not text else "DUPLICATE"
        if new_tokens:
            self.seen_tokens.update(tokens)
            status = "KEEP"
        self._total += 1
        self._kept += status == "KEEP"
        self._empty += status == "EMPTY"
        return {
            "order": self._total,
            "note_id": note["noteId"],
            "status": status,
            "text": text,
            "tokens": " | ".join(sorted(tokens)),
            "new_tokens": " | ".join(sorted(new_tokens)),
        }

    @property
    def summary(self) -> DedupSummary:
        return DedupSummary(
            self._total,
            self._kept,
            self._total - self._kept,
            self._empty,
            len(self.seen_tokens),
        )


class Deduplicator:
    def __init__(self, tokenizer: Tokenizer, front_field: str) -> None:
        self._tokenizer = tokenizer
        self._front_field = front_field

    def iter_analyze(
        self,
        notes: Iterable[AnkiNote],
        initial_seen: set[str] | None = None,
    ) -> DeduplicationStream:
        """Create independent lazy analysis; the seed is copied, never mutated."""
        return DeduplicationStream(
            notes, self._tokenizer, self._front_field, initial_seen
        )

    def analyze(
        self,
        notes: Iterable[AnkiNote],
        initial_seen: set[str] | None = None,
    ) -> AnalysisResult:
        """Collect streaming analysis in the historical result shape."""
        stream = self.iter_analyze(notes, initial_seen)
        rows = list(stream)
        return AnalysisResult(
            [row["note_id"] for row in rows if row["status"] == "KEEP"],
            [row["note_id"] for row in rows if row["status"] != "KEEP"],
            rows,
            stream.seen_tokens,
        )


def dedup_to_csv(
    notes: Iterable[AnkiNote],
    tokenizer: Tokenizer,
    path: str | Path,
    *,
    front_field: str = "Front",
    initial_seen: set[str] | None = None,
) -> DedupSummary:
    """Analyze directly to an atomic CSV without retaining result rows."""
    stream = Deduplicator(tokenizer, front_field).iter_analyze(notes, initial_seen)
    export_csv(stream, path)
    return stream.summary


def export_csv(rows: Iterable[ReportRow], path: str | Path) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with atomic_text(output_path, newline="") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=["order", "note_id", "status", "text", "tokens", "new_tokens"],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "order": row["order"],
                    "note_id": row["note_id"],
                    "status": row["status"],
                    "text": _escape_csv_field(row["text"]),
                    "tokens": _escape_csv_field(row["tokens"]),
                    "new_tokens": _escape_csv_field(row["new_tokens"]),
                }
            )


def _load_token_cache(cache_path: str) -> set[str]:
    """Load a persisted token cache, returning an empty set on any failure."""
    try:
        p = Path(cache_path)
        if p.exists():
            with p.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
                if not isinstance(data, list) or any(
                    not isinstance(t, str) for t in data
                ):
                    raise TypeError("Token cache must be an array of strings")
                return set(data)
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Failed to load token cache from %s: %s", cache_path, exc)
    return set()


def _save_token_cache(cache_path: str, tokens: set[str]) -> None:
    """Persist the seen-token set to a JSON cache file."""
    try:
        save_json(cache_path, sorted(tokens))
    except (OSError, TypeError) as exc:
        logger.warning("Failed to save token cache to %s: %s", cache_path, exc)


def _log_summary(
    deck_name: str,
    total: int,
    keep: int,
    duplicate: int,
    unique_tokens: int,
    csv_path: str,
) -> None:
    logger.info("Deck: %s", deck_name)
    logger.info("Total: %d", total)
    logger.info("Keep: %d", keep)
    logger.info("Duplicate: %d", duplicate)
    logger.info("Unique tokens: %d", unique_tokens)
    logger.info("CSV: %s", csv_path)


def _finish_run(
    config: DedupConfig, duplicate_ids: list[int], seen: set[str], client: DedupGateway
) -> None:
    if config.tag_duplicates and not config.dry_run and duplicate_ids:
        client.add_tags(duplicate_ids, config.duplicate_tag)
    if config.token_cache_path and not config.dry_run:
        _save_token_cache(config.token_cache_path, seen)


def run_deduplication(
    config: DedupConfig,
    tokenizer: Tokenizer,
    *,
    client: DedupGateway | None = None,
) -> AnalysisResult:
    """Collect a compatible report. Injected clients remain caller-owned."""
    if client is None:
        owned = AnkiClient(config.anki_url)
        try:
            return run_deduplication(config, tokenizer, client=owned)
        finally:
            owned.close()
    initial_seen = (
        _load_token_cache(config.token_cache_path) if config.token_cache_path else set()
    )
    note_ids = client.find_notes(search_term("deck", config.deck_name))
    notes = validated_notes(
        client.iter_notes(note_ids),
        required_fields=(config.front_field,),
        check_unique=False,
    )
    result = Deduplicator(tokenizer, config.front_field).analyze(notes, initial_seen)
    # Preserve legacy empty-deck behavior, including an untouched cache.
    if not note_ids:
        result = AnalysisResult([], [], [], set())
    export_csv(result.rows, config.export_csv_path)
    _log_summary(
        config.deck_name,
        len(result.rows),
        len(result.keep_ids),
        len(result.duplicate_ids),
        len(result.seen_tokens),
        config.export_csv_path,
    )
    if note_ids:
        _finish_run(config, result.duplicate_ids, result.seen_tokens, client)
    return result


def stream_deduplication(config: DedupConfig, tokenizer: Tokenizer) -> DedupSummary:
    """Fetch/analyze/export by batch. Retain duplicate IDs only when tagging.

    AnkiConnect findNotes still returns all IDs. Note bodies and report rows
    stream; the cache and accumulated vocabulary scale with distinct tokens.
    """
    initial_seen = (
        _load_token_cache(config.token_cache_path) if config.token_cache_path else set()
    )
    with AnkiClient(config.anki_url) as client:
        ids = client.find_notes(search_term("deck", config.deck_name))
        notes = validated_notes(
            client.iter_notes(ids),
            required_fields=(config.front_field,),
            check_unique=False,
        )
        stream = Deduplicator(tokenizer, config.front_field).iter_analyze(
            notes, initial_seen if ids else None
        )
        duplicate_ids: list[int] = []

        def rows() -> Iterator[ReportRow]:
            for row in stream:
                if (
                    config.tag_duplicates
                    and not config.dry_run
                    and row["status"] != "KEEP"
                ):
                    duplicate_ids.append(row["note_id"])
                yield row

        export_csv(rows(), config.export_csv_path)
        if ids:
            _finish_run(config, duplicate_ids, stream.seen_tokens, client)
        return stream.summary


__all__ = [
    "AnkiField",
    "AnkiNote",
    "AnalysisResult",
    "DedupConfig",
    "Deduplicator",
    "ReportRow",
    "export_csv",
    "run_deduplication",
    "dedup_texts",
    "DedupSummary",
    "DeduplicationStream",
    "dedup_to_csv",
    "stream_deduplication",
]


def dedup_texts(
    texts: Iterable[str],
    tokenizer: Tokenizer,
    front_field: str = "Front",
) -> AnalysisResult:
    """Deduplicate a list of plain text strings.

    Args:
        texts: List of text strings to analyze for duplicates.
        tokenizer: Tokenizer instance used to extract tokens from each text.
        front_field: Field name to use when constructing note-like dicts.


    Returns:
        An ``AnalysisResult`` with keep/duplicate IDs and report rows.
    """
    notes: Iterator[AnkiNote] = (
        {
            "noteId": idx,
            "fields": {front_field: {"value": text}},
        }
        for idx, text in enumerate(texts, start=1)
    )
    return Deduplicator(tokenizer, front_field).analyze(notes)
