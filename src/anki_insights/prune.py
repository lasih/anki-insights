"""Front-field word-count filters and additive Anki tags."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from operator import gt, lt
from typing import Literal

from .anki import AnkiClient, deck_query
from .notes import AnkiNote, field_value
from .paths import ANKI_URL
from .text import cloze_text, visible_text
from .tokenizers import build_word_counter


def _validate_threshold(n: int) -> None:
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError("n must be a non-negative integer")


def _select(
    notes: Iterable[AnkiNote],
    n: int,
    field: str,
    over: bool,
    count_words: Callable[[str], int],
) -> list[int]:
    compare = gt if over else lt
    selected = []
    for note in notes:
        count = count_words(cloze_text(visible_text(field_value(note, field))))
        if compare(count, n):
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
    _validate_threshold(n)
    return _select(notes, n, front_field, False, build_word_counter(language))


def over_words(
    notes: Iterable[AnkiNote],
    n: int,
    front_field: str = "Front",
    *,
    language: str | None = None,
) -> list[int]:
    """Return note IDs whose front contains strictly more than n words."""
    _validate_threshold(n)
    return _select(notes, n, front_field, True, build_word_counter(language))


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
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    client: AnkiClient | None = None,
) -> WordFlagResult:
    """Tag matching notes, or preview matches without changing the collection."""
    if mode not in {"less_than", "over"}:
        raise ValueError("mode must be 'less_than' or 'over'")
    _validate_threshold(n)
    count_words = build_word_counter(language)
    client = client if client is not None else AnkiClient(anki_url)
    note_ids = client.find_notes(deck_query(deck))
    result = WordFlagResult(
        f"{mode}_{n}_words",
        _select(
            client.iter_notes(note_ids), n, front_field, mode == "over", count_words
        ),
        len(note_ids),
    )
    if not dry_run and result.note_ids:
        client.add_tags(result.note_ids, result.tag)
    return result
