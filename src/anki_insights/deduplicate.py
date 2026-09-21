from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TypedDict

from .anki import AnkiClient, deck_query
from .notes import AnkiField, AnkiNote
from .storage import save_csv
from .tokenization import tokenized_notes
from .tokenizers import Tokenizer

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

    def analyze(
        self, notes: Iterable[AnkiNote], initial_seen: set[str] | None = None
    ) -> AnalysisResult:
        seen = set(initial_seen or ())
        keep_ids: list[int] = []
        duplicate_ids: list[int] = []
        rows: list[ReportRow] = []

        for order, (note_id, text, tokens) in enumerate(
            tokenized_notes(notes, self._tokenizer, self._front_field), start=1
        ):
            new_tokens = tokens - seen

            if new_tokens:
                keep_ids.append(note_id)
                seen.update(new_tokens)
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


def export_csv(rows: Iterable[ReportRow], path: str) -> None:
    save_csv(rows, path, list(ReportRow.__annotations__))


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
    """Recompute coverage and refresh duplicate tags from the current deck."""
    client = client if client is not None else AnkiClient(config.anki_url)
    notes = client.iter_notes(client.find_notes(deck_query(config.deck_name)))
    result = Deduplicator(tokenizer, config.front_field).analyze(notes)
    export_csv(result.rows, config.export_csv_path)
    if config.tag_duplicates:
        client.add_tags(result.duplicate_ids, config.duplicate_tag)
        client.remove_tags(result.keep_ids, config.duplicate_tag)
    logger.info(
        "Deck: %s Keep: %d Duplicate: %d CSV: %s",
        config.deck_name,
        len(result.keep_ids),
        len(result.duplicate_ids),
        config.export_csv_path,
    )
    return result
