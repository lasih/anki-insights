"""Read-only deck inventories and frequency-list coverage, one word per line."""

from __future__ import annotations

import csv
import unicodedata
from collections.abc import Generator, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass
from itertools import chain, islice
from pathlib import Path
from typing import Literal

from .anki import AnkiClient, AnkiNote, batches, deck_query
from .storage import atomic_text
from .text import cloze_text, field_value, normalize_whitespace, visible_text
from .tokenizers import (
    BatchTokenizer,
    Tokenizer,
    build_vocabulary_tokenizer,
    language_code,
)

VocabularyKind = Literal["deck", "frequent", "missing"]
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})


def vocabulary_path(
    output_dir: str | Path, language: str, kind: VocabularyKind
) -> Path:
    return Path(output_dir) / f"{language_code(language)}_{kind}_words.txt"


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_APOSTROPHES).casefold()


def _text(text: str) -> str:
    return _normalize(normalize_whitespace(cloze_text(visible_text(text))))


def _tokens(
    texts: Iterable[str], tokenizer: Tokenizer, *, batch_size: int = 256
) -> Iterator[set[str]]:
    for batch in batches((_text(text) for text in texts), batch_size):
        results = (
            tokenizer.tokenize_many(batch)
            if isinstance(tokenizer, BatchTokenizer)
            else (tokenizer.tokenize(text) for text in batch)
        )
        for text, tokens in zip(batch, results, strict=True):
            yield (
                {
                    word
                    for token in tokens
                    if (word := _normalize(token).strip())
                    and any(c.isalpha() for c in word)
                }
                if text
                else set()
            )


@dataclass(frozen=True)
class DeckVocabulary:
    words: list[str]
    total_notes: int
    empty_notes: int


def deck_vocabulary(
    notes: Iterable[AnkiNote], tokenizer: Tokenizer, field: str = "Front"
) -> DeckVocabulary:
    """Inventory only the target-language field, including all note states."""
    if not field.strip():
        raise ValueError("field must not be empty")

    def texts() -> Iterator[str]:
        for note in notes:
            if field not in note.get("fields", {}):
                raise ValueError(
                    f"Note {note['noteId']} has no field {field!r}; select --field "
                    "with the target-language text."
                )
            yield field_value(note, field)

    words: set[str] = set()
    total = empty = 0
    for tokens in _tokens(texts(), tokenizer):
        total += 1
        empty += not tokens
        words.update(tokens)
    return DeckVocabulary(sorted(words), total, empty)


def save_words(words: Iterable[str], path: str | Path) -> None:
    """Atomically save distinct, normalized tokens in their supplied order."""
    with atomic_text(path) as handle:
        seen: set[str] = set()
        for word in words:
            if not word or word != word.strip() or "\n" in word or "\r" in word:
                raise ValueError("Each word must be non-empty and occupy one line")
            if word not in seen:
                handle.write(word + "\n")
                seen.add(word)


def _validate_limit(limit: int | None) -> None:
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer")


def _unique(words: Iterable[str]) -> Iterator[str]:
    seen: set[str] = set()
    for word in words:
        if word not in seen:
            seen.add(word)
            yield word


def load_words(path: str | Path, *, limit: int | None = None) -> list[str]:
    """Read an exported inventory without retokenizing already segmented words."""
    _validate_limit(limit)
    with Path(path).open(encoding="utf-8-sig") as handle:
        words = _unique(word for line in handle if (word := line.strip()))
        return list(islice(words, limit))


def export_deck_vocabulary(
    decks: str | Iterable[str],
    language: str,
    *,
    field: str = "Front",
    output_dir: str | Path = "vocabulary",
    anki_url: str = "http://localhost:8765",
    client: AnkiClient | None = None,
) -> DeckVocabulary:
    """Refresh a language inventory from one or more decks without changing Anki."""
    if not field.strip():
        raise ValueError("field must not be empty")
    names = [decks] if isinstance(decks, str) else list(decks)
    if not names or any(not name.strip() for name in names):
        raise ValueError("At least one non-empty deck name is required")
    path = vocabulary_path(output_dir, language, "deck")
    tokenizer = build_vocabulary_tokenizer(language)
    client = client if client is not None else AnkiClient(anki_url)
    # Parent decks can overlap their children; each note is fetched only once.
    ids = list(
        dict.fromkeys(
            note_id for name in names for note_id in client.find_notes(deck_query(name))
        )
    )
    result = deck_vocabulary(client.iter_notes(ids), tokenizer, field)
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
    _validate_limit(limit)
    words: dict[str, None] = {}
    # A single entry may satisfy the limit. Avoid prefetching later entries,
    # which may be expensive or malformed and are outside the requested range.
    for tokens in _tokens(entries, tokenizer, batch_size=1 if limit else 256):
        for word in sorted(tokens):
            words.setdefault(word, None)
            if limit is not None and len(words) >= limit:
                return list(words)
    return list(words)


def import_frequency_vocabulary(
    source: str | Path,
    language: str,
    *,
    output_dir: str | Path = "vocabulary",
    word_column: int | None = None,
    delimiter: str | None = None,
    skip_lines: int = 0,
    limit: int | None = None,
) -> list[str]:
    """Normalize a UTF-8 word list; optionally select a 1-based word column."""
    _validate_limit(limit)
    if word_column is not None and (type(word_column) is not int or word_column < 1):
        raise ValueError("word_column must be a positive integer")
    if type(skip_lines) is not int or skip_lines < 0:
        raise ValueError("skip_lines must be a non-negative integer")
    if delimiter is not None and (len(delimiter) != 1 or word_column is None):
        raise ValueError("delimiter must be one character and requires word_column")
    source = Path(source)
    # Protect all workflow outputs from accidentally being used as raw input.
    for kind in ("deck", "frequent", "missing"):
        if source.resolve() == vocabulary_path(output_dir, language, kind).resolve():
            raise ValueError("Frequency source must differ from vocabulary outputs")
    with closing(
        _frequency_entries(source, word_column, delimiter, skip_lines)
    ) as entries:
        words = frequency_vocabulary(
            entries, build_vocabulary_tokenizer(language), limit=limit
        )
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
    """Compare exact normalized tokens and retain frequency-list priority."""
    _validate_limit(limit)
    deck = set(deck_words)
    frequent = list(islice(_unique(frequent_words), limit))
    missing = [word for word in frequent if word not in deck]
    return VocabularyCoverage(
        len(deck), len(frequent), len(frequent) - len(missing), missing
    )


def export_missing_words(
    language: str, *, output_dir: str | Path = "vocabulary", limit: int | None = None
) -> VocabularyCoverage:
    """Compare saved lists offline; no Anki connection or NLP library is needed."""
    _validate_limit(limit)
    result = find_missing_words(
        load_words(vocabulary_path(output_dir, language, "deck")),
        load_words(vocabulary_path(output_dir, language, "frequent"), limit=limit),
        limit=limit,
    )
    save_words(result.missing_words, vocabulary_path(output_dir, language, "missing"))
    return result
