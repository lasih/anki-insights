"""Front-field word-count filters and additive Anki tags."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .anki import AnkiClient, AnkiNote, deck_query
from .text import field_value, visible_text
from .tokenizers import build_word_counter


def _validate_threshold(n: int) -> None:
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a non-negative integer")


def _select(
    notes: Iterable[AnkiNote],
    n: int,
    field: str,
    over: bool,
    language: str | None,
) -> list[int]:
    _validate_threshold(n)
    count_words = build_word_counter(language)
    selected = []
    for note in notes:
        count = count_words(visible_text(field_value(note, field)))
        if (count > n) if over else (count < n):
            selected.append(note["noteId"])
    return selected


def less_than_words(
    notes: Iterable[AnkiNote],
    n: int,
    front_field: str = "Front",
    *,
    language: str | None = None,
) -> list[int]:
    """Return note IDs whose front contains strictly fewer than n words."""
    return _select(notes, n, front_field, over=False, language=language)


def over_words(
    notes: Iterable[AnkiNote],
    n: int,
    front_field: str = "Front",
    *,
    language: str | None = None,
) -> list[int]:
    """Return note IDs whose front contains strictly more than n words."""
    return _select(notes, n, front_field, over=True, language=language)


@dataclass(frozen=True)
class WordFlagResult:
    tag: str
    note_ids: list[int]
    total: int


def run_word_flag(
    deck: str,
    n: int,
    mode: Literal["less_than", "over"],
    *,
    front_field: str = "Front",
    language: str | None = None,
    anki_url: str = "http://localhost:8765",
    dry_run: bool = False,
    client: AnkiClient | None = None,
) -> WordFlagResult:
    """Tag matching notes, or preview matches without changing the collection."""
    if mode not in {"less_than", "over"}:
        raise ValueError("mode must be 'less_than' or 'over'")
    select = less_than_words if mode == "less_than" else over_words
    _validate_threshold(n)
    client = client if client is not None else AnkiClient(anki_url)
    notes = client.get_notes(client.find_notes(deck_query(deck)))
    result = WordFlagResult(
        f"{mode}_{n}_words",
        select(notes, n, front_field, language=language),
        len(notes),
    )
    if not dry_run and result.note_ids:
        client.add_tags(result.note_ids, result.tag)
    return result
