from __future__ import annotations

import csv
import json
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from .anki import AnkiClient, deck_query
from .iterables import batches
from .normalization import LexicalNormalizer, learning_text
from .notes import AnkiField, AnkiNote, field_value, required_field_value
from .storage import atomic_text
from .text import normalize_whitespace, strip_html
from .tokenizers import BatchTokenizer, Tokenizer

__all__ = [
    "AnkiField",
    "AnkiNote",
    "AnalysisResult",
    "DedupConfig",
    "Deduplicator",
    "LemmaDedupResult",
    "LemmaReportRow",
    "ReportRow",
    "dedup_texts",
    "dedup_lemmas",
    "export_csv",
    "run_deduplication",
    "run_lemma_deduplication",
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


def export_csv(rows: Iterable[ReportRow], path: str) -> None:
    with atomic_text(path) as csv_file:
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
        with atomic_text(cache) as handle:
            json.dump(sorted(result.seen_tokens), handle, ensure_ascii=False)
    logger.info(
        "Deck: %s Keep: %d Duplicate: %d CSV: %s",
        config.deck_name,
        len(result.keep_ids),
        len(result.duplicate_ids),
        config.export_csv_path,
    )
    return result


class LemmaReportRow(TypedDict):
    note_id: int
    status: str
    text: str
    forms: str
    normalization: str
    new_lemmas: str
    new_forms: str
    new_grammar: str


@dataclass(frozen=True)
class LemmaDedupResult:
    keep_ids: list[int]
    review_ids: list[int]
    duplicate_ids: list[int]
    rows: list[LemmaReportRow]


def dedup_lemmas(
    notes: Iterable[AnkiNote], normalizer: LexicalNormalizer, field: str = "Front"
) -> LemmaDedupResult:
    """Keep new lemmas; separate new forms/grammar from redundant-vocabulary candidates.

    Root-family similarity never makes a note redundant. REVIEW_FORM notes remain
    represented in the running inventory because they are retained pending review.
    """
    if not field.strip():
        raise ValueError("field must not be empty")
    seen_lemmas: set[str] = set()
    seen_forms: set[str] = set()
    seen_grammar: set[str] = set()
    keep: list[int] = []
    review: list[int] = []
    duplicates: list[int] = []
    rows: list[LemmaReportRow] = []
    for batch in batches(notes, 256):
        texts = [required_field_value(note, field) for note in batch]
        for note, raw, words in zip(
            batch, texts, normalizer.analyze_many(texts), strict=True
        ):
            text = learning_text(raw)
            lemmas = {word.lemma for word in words}
            forms = {word.form for word in words}
            grammar = {
                f"{word.lemma} [{word.grammar}]" for word in words if word.grammar
            }
            new_lemmas = lemmas - seen_lemmas
            new_forms = forms - seen_forms
            new_grammar = grammar - seen_grammar
            if new_lemmas:
                status = "KEEP"
                keep.append(note["noteId"])
            elif new_forms or new_grammar:
                status = "REVIEW_FORM"
                review.append(note["noteId"])
            else:
                status = "DUPLICATE" if words else "EMPTY"
                duplicates.append(note["noteId"])
            rows.append(
                {
                    "note_id": note["noteId"],
                    "status": status,
                    "text": text,
                    "forms": " | ".join(sorted(forms)),
                    "normalization": " | ".join(
                        sorted({f"{word.form} → {word.lemma}" for word in words})
                    ),
                    "new_lemmas": " | ".join(sorted(new_lemmas)),
                    "new_forms": " | ".join(sorted(new_forms)),
                    "new_grammar": " | ".join(sorted(new_grammar)),
                }
            )
            seen_lemmas.update(lemmas)
            seen_forms.update(forms)
            seen_grammar.update(grammar)
    return LemmaDedupResult(keep, review, duplicates, rows)


def run_lemma_deduplication(
    config: DedupConfig,
    normalizer: LexicalNormalizer,
    *,
    client: AnkiClient | None = None,
) -> LemmaDedupResult:
    """Export inspectable candidates and optionally refresh the two review tags."""
    if config.token_cache_path:
        raise ValueError(
            "Lemma dedup requires a fresh analysis; --cache-path is not supported"
        )
    client = client if client is not None else AnkiClient(config.anki_url)
    result = dedup_lemmas(
        client.iter_notes(client.find_notes(deck_query(config.deck_name))),
        normalizer,
        config.front_field,
    )
    with atomic_text(config.export_csv_path) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "note_id",
                "status",
                "text",
                "forms",
                "normalization",
                "new_lemmas",
                "new_forms",
                "new_grammar",
            ],
        )
        writer.writeheader()
        writer.writerows(result.rows)
    with atomic_text(
        Path(config.export_csv_path).with_suffix(".profile.json")
    ) as handle:
        json.dump(normalizer.profile, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    if config.tag_duplicates:
        client.remove_tags(
            [row["note_id"] for row in result.rows], "lemma_duplicate lemma_review"
        )
        client.add_tags(result.duplicate_ids, "lemma_duplicate")
        client.add_tags(result.review_ids, "lemma_review")
    return result
