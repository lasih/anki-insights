from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set, TypedDict, cast

from anki_insights.anki import AnkiClient
from anki_insights.html_utils import normalize_whitespace, strip_html
from anki_insights.tokenizers import Tokenizer
from anki_insights.utils import save_json, search_term

logger = logging.getLogger(__name__)


class AnkiField(TypedDict):
    """A single Anki note field with its HTML value."""

    value: str


class AnkiNote(TypedDict, total=False):
    """An Anki note as returned by the AnkiConnect ``notesInfo`` action."""

    noteId: int
    fields: Dict[str, AnkiField]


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

    keep_ids: List[int]
    duplicate_ids: List[int]
    rows: List[ReportRow]
    seen_tokens: Set[str]


def _escape_csv_field(value: str) -> str:
    """Escape a field to prevent CSV formula injection (e.g. =, +, -, @)."""
    if value and (
        value[0] in {"\t", "\r", "\n"}
        or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


class Deduplicator:
    def __init__(self, tokenizer: Tokenizer, front_field: str) -> None:
        self._tokenizer = tokenizer
        self._front_field = front_field

    def _extract_text(self, note: AnkiNote) -> str:
        fields = note.get("fields")
        if not fields or not isinstance(fields, dict):
            raw = ""
        else:
            anki_field = fields.get(self._front_field)
            if anki_field and isinstance(anki_field, dict):
                raw = anki_field.get("value", "")
            else:
                raw = ""

        return normalize_whitespace(strip_html(str(raw)))

    def analyze(
        self, notes: List[AnkiNote], initial_seen: Set[str] | None = None
    ) -> AnalysisResult:
        seen: Set[str] = set(initial_seen or set())
        keep_ids: List[int] = []
        duplicate_ids: List[int] = []
        rows: List[ReportRow] = []

        for order, note in enumerate(notes, start=1):
            note_id = note["noteId"]
            text = self._extract_text(note)

            if not text:
                duplicate_ids.append(note_id)
                rows.append(
                    {
                        "order": order,
                        "note_id": note_id,
                        "status": "EMPTY",
                        "text": text,
                        "tokens": "",
                        "new_tokens": "",
                    }
                )
                continue

            tokens = self._tokenizer.tokenize(text)
            new_tokens = tokens - seen

            if new_tokens:
                keep_ids.append(note_id)
                seen.update(tokens)
                status = "KEEP"
            else:
                duplicate_ids.append(note_id)
                status = "DUPLICATE"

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


def export_csv(rows: List[ReportRow], path: str) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", newline="", encoding="utf-8") as csv_file:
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


def _load_token_cache(cache_path: str) -> Set[str]:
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
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        logger.warning("Failed to load token cache from %s: %s", cache_path, exc)
    return set()


def _save_token_cache(cache_path: str, tokens: Set[str]) -> None:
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


def run_deduplication(config: DedupConfig, tokenizer: Tokenizer) -> AnalysisResult:
    from anki_insights.collection import require_fields, validate_notes

    client = AnkiClient(config.anki_url)
    deduplicator = Deduplicator(tokenizer, config.front_field)

    # optional persistent token cache (useful for incremental runs)
    cache_path = config.token_cache_path
    initial_seen: Set[str] = _load_token_cache(cache_path) if cache_path else set()

    note_ids = client.find_notes(search_term("deck", config.deck_name))
    notes = client.get_notes(note_ids)
    require_fields(validate_notes(notes), config.front_field)
    if not note_ids:
        result = AnalysisResult([], [], [], set())
        export_csv(result.rows, config.export_csv_path)
        _log_summary(config.deck_name, 0, 0, 0, 0, config.export_csv_path)
        return result
    # `client.get_notes` returns untyped dicts from AnkiConnect; cast for analysis
    notes_typed = cast(List[AnkiNote], notes)
    result = deduplicator.analyze(notes_typed, initial_seen=initial_seen)

    # persist seen tokens back to cache if requested
    export_csv(result.rows, config.export_csv_path)

    _log_summary(
        config.deck_name,
        len(notes),
        len(result.keep_ids),
        len(result.duplicate_ids),
        len(result.seen_tokens),
        config.export_csv_path,
    )

    if config.tag_duplicates and not config.dry_run and result.duplicate_ids:
        client.add_tags(result.duplicate_ids, config.duplicate_tag)

    if cache_path and not config.dry_run:
        _save_token_cache(cache_path, result.seen_tokens)
    return result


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
]


def dedup_texts(
    texts: List[str],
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
    notes: List[AnkiNote] = [
        {
            "noteId": idx,
            "fields": {front_field: {"value": text}},
        }
        for idx, text in enumerate(texts, start=1)
    ]
    return Deduplicator(tokenizer, front_field).analyze(notes)
