"""Read-only deck inventories and frequency-list coverage, one word per line."""

from __future__ import annotations

import csv
from collections.abc import Generator, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from itertools import chain, islice
from pathlib import Path
from typing import Literal

from .anki import AnkiClient, deck_query
from .iterables import unique, validate_limit
from .notes import AnkiNote, required_field_value
from .paths import ANKI_URL, output_directory
from .storage import load_words as load_words
from .storage import save_words as save_words
from .tokenization import surface_tokens
from .tokenizers import (
    Tokenizer,
    build_tokenizer,
    language_code,
)

VocabularyKind = Literal["deck", "frequent", "missing"]


def vocabulary_path(
    output_dir: str | Path | None, language: str, kind: VocabularyKind
) -> Path:
    return (
        output_directory(language, "vocabulary", output_dir)
        / f"{language_code(language)}_{kind}_words.txt"
    )


@dataclass(frozen=True)
class DeckVocabulary:
    words: list[str]
    total_notes: int
    empty_notes: int


def _deck_texts(notes: Iterable[AnkiNote], field: str) -> Iterator[str]:
    for note in notes:
        yield required_field_value(note, field)


def _invalidate_coverage(output_dir: str | Path | None, language: str) -> None:
    """Remove derived snapshots before committing a new inventory/comparison."""
    vocabulary_path(output_dir, language, "missing").unlink(missing_ok=True)


def deck_vocabulary(
    notes: Iterable[AnkiNote], tokenizer: Tokenizer, field: str = "Front"
) -> DeckVocabulary:
    """Inventory only the target-language field, including all note states."""
    if not field.strip():
        raise ValueError("field must not be empty")

    words: set[str] = set()
    total = empty = 0
    for _, tokens in surface_tokens(_deck_texts(notes, field), tokenizer):
        total += 1
        empty += not tokens
        words.update(tokens)
    return DeckVocabulary(sorted(words), total, empty)


def export_deck_vocabulary(
    decks: str | Iterable[str],
    language: str,
    *,
    field: str = "Front",
    output_dir: str | Path | None = None,
    anki_url: str = ANKI_URL,
    client: AnkiClient | None = None,
) -> DeckVocabulary:
    """Refresh a language inventory from one or more decks without changing Anki."""
    if not field.strip():
        raise ValueError("field must not be empty")
    names = [decks] if isinstance(decks, str) else list(decks)
    if not names or any(not name.strip() for name in names):
        raise ValueError("At least one non-empty deck name is required")
    path = vocabulary_path(output_dir, language, "deck")
    tokenizer = build_tokenizer(language)
    client = client if client is not None else AnkiClient(anki_url)
    # Parent decks can overlap their children; each note is fetched only once.
    ids = list(
        dict.fromkeys(
            note_id for name in names for note_id in client.find_notes(deck_query(name))
        )
    )
    result = deck_vocabulary(client.iter_notes(ids), tokenizer, field)
    _invalidate_coverage(output_dir, language)
    save_words(result.words, path)
    return result


def _frequency_entries(
    source: Path, word_column: int | None, delimiter: str | None, skip_lines: int
) -> Generator[str, None, None]:
    with source.open(encoding="utf-8-sig", newline="") as handle:
        lines = islice(enumerate(handle, 1), skip_lines, None)
        for number, line in lines:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if word_column is None:
                yield line
                continue
            if delimiter is None:
                cells = line.split()
            else:
                # Share the iterator so quoted records can consume continuation
                # lines, including blank/comment-like content inside a cell.
                reader = csv.reader(
                    chain([line], (content for _, content in lines)),
                    delimiter=delimiter,
                    strict=True,
                )
                try:
                    cells = next(reader)
                except csv.Error as exc:
                    raise ValueError(
                        f"{source}:{number}: invalid delimited row: {exc}"
                    ) from exc
            if len(cells) < word_column:
                raise ValueError(
                    f"{source}:{number}: expected word column {word_column}, "
                    f"found {len(cells)} columns"
                )
            yield cells[word_column - 1]


def frequency_vocabulary(
    entries: Iterable[str], tokenizer: Tokenizer, *, limit: int | None = None
) -> list[str]:
    """Deduplicate tokens by first entry; tokens within an entry sort alphabetically."""
    validate_limit(limit)
    tokens = surface_tokens(entries, tokenizer, batch_size=1 if limit else 256)
    return list(
        islice(unique(word for _, group in tokens for word in sorted(group)), limit)
    )


def import_frequency_vocabulary(
    source: str | Path,
    language: str,
    *,
    output_dir: str | Path | None = None,
    word_column: int | None = None,
    delimiter: str | None = None,
    skip_lines: int = 0,
    limit: int | None = None,
) -> list[str]:
    """Tokenize a UTF-8 word list; optionally select a 1-based word column."""
    validate_limit(limit)
    if word_column is not None and (type(word_column) is not int or word_column < 1):
        raise ValueError("word_column must be a positive integer")
    if type(skip_lines) is not int or skip_lines < 0:
        raise ValueError("skip_lines must be a non-negative integer")
    if delimiter is not None and (len(delimiter) != 1 or word_column is None):
        raise ValueError("delimiter must be one character and requires word_column")
    source = Path(source)
    output_dir = output_directory(language, "vocabulary", output_dir)
    # Protect all workflow outputs from accidentally being used as raw input.
    code = language_code(language)
    outputs = [
        vocabulary_path(output_dir, code, kind)
        for kind in ("deck", "frequent", "missing")
    ]
    if source.resolve() in {path.resolve() for path in outputs}:
        raise ValueError("Frequency source must differ from vocabulary outputs")
    with closing(
        _frequency_entries(source, word_column, delimiter, skip_lines)
    ) as entries:
        words = frequency_vocabulary(entries, build_tokenizer(language), limit=limit)
    _invalidate_coverage(output_dir, language)
    save_words(words, vocabulary_path(output_dir, language, "frequent"))
    return words


@dataclass(frozen=True)
class VocabularyCoverage:
    deck_words: int
    frequent_words: int
    covered_words: int
    missing_words: list[str]

    @property
    def coverage_percent(self) -> float | None:
        if not self.frequent_words:
            return None
        return 100 * self.covered_words / self.frequent_words


def find_missing_words(
    deck_words: Iterable[str],
    frequent_words: Iterable[str],
    *,
    limit: int | None = None,
) -> VocabularyCoverage:
    """Compare case-insensitive word forms and retain frequency-list priority."""
    validate_limit(limit)
    deck = {word.lower() for word in deck_words}
    frequent = list(islice(unique(word.lower() for word in frequent_words), limit))
    missing = [word for word in frequent if word not in deck]
    return VocabularyCoverage(
        len(deck), len(frequent), len(frequent) - len(missing), missing
    )


def export_missing_words(
    language: str, *, output_dir: str | Path | None = None, limit: int | None = None
) -> VocabularyCoverage:
    """Compare saved lists offline; no Anki connection or NLP library is needed."""
    validate_limit(limit)
    result = find_missing_words(
        load_words(vocabulary_path(output_dir, language, "deck")),
        load_words(vocabulary_path(output_dir, language, "frequent"), limit=limit),
    )
    _invalidate_coverage(output_dir, language)
    save_words(result.missing_words, vocabulary_path(output_dir, language, "missing"))
    return result
