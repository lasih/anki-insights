from __future__ import annotations

import logging
from dataclasses import dataclass, field

from anki_insights.anki import AnkiClient
from anki_insights.core.collection import snapshot_notes, validated_notes
from anki_insights.core.html_utils import normalize_whitespace, strip_html
from anki_insights.core.models import AnkiNote
from anki_insights.core.text import count_words
from anki_insights.utils import search_term

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PruneConfig:
    """Configuration for a card-length pruning run."""

    anki_url: str
    deck_name: str
    max_words: int = 10
    front_field: str = "Front"
    back_field: str = "Back"
    dry_run: bool = False
    language: str | None = None
    backup_root: str = "backup"

    def __post_init__(self) -> None:
        if self.max_words < 1:
            raise ValueError("max_words must be positive")


@dataclass(frozen=True)
class PruneCandidate:
    """A note flagged for removal because a field exceeds the word limit."""

    note_id: int
    field_name: str
    word_count: int
    text: str


@dataclass(frozen=True)
class PruneResult:
    """Result of a card-length pruning run."""

    checked: int
    removed_ids: list[int]
    candidates: list[PruneCandidate] = field(default_factory=list)
    backup: str = ""
    dry_run: bool = False


def _extract_field_text(note: AnkiNote, field_name: str) -> str:
    fields = note.get("fields")
    if not fields or not isinstance(fields, dict):
        return ""
    anki_field = fields.get(field_name)
    if not anki_field or not isinstance(anki_field, dict):
        return ""
    raw = anki_field.get("value", "")
    return normalize_whitespace(strip_html(str(raw)))


def _word_count(text: str) -> int:
    if not text:
        return 0
    return len(text.split())


class CardLengthFilter:
    """Flags notes whose front or back field exceeds a word-count limit."""

    def __init__(
        self,
        max_words: int,
        front_field: str = "Front",
        back_field: str = "Back",
        language: str | None = None,
    ) -> None:
        if max_words < 1:
            raise ValueError("max_words must be positive")
        self._language = language
        self._max_words = max_words
        self._front_field = front_field
        self._back_field = back_field

    def _best_for(self, note: AnkiNote) -> PruneCandidate | None:
        """Return the over-limit field with the highest word count, if any."""
        note_id = note["noteId"]
        best: PruneCandidate | None = None

        for field_name in (self._front_field, self._back_field):
            text = _extract_field_text(note, field_name)
            count = (
                count_words(note["fields"][field_name]["value"], self._language)
                if self._language
                else _word_count(text)
            )

            if count > self._max_words and (
                best is None or count > best.word_count
            ):
                best = PruneCandidate(
                    note_id=note_id,
                    field_name=field_name,
                    word_count=count,
                    text=text,
                )

        return best

    def find_over_limit(self, notes: list[AnkiNote]) -> list[PruneCandidate]:
        """Return one candidate per note whose front or back is over the limit."""
        return [
            candidate
            for note in notes
            if (candidate := self._best_for(note)) is not None
        ]


def _log_summary(deck_name: str, checked: int, removed: int, dry_run: bool) -> None:
    logger.info("Deck: %s", deck_name)
    logger.info("Checked: %d", checked)
    if dry_run:
        logger.info("Would remove: %d", removed)
    else:
        logger.info("Removed: %d", removed)


def prune_long_cards(config: PruneConfig) -> PruneResult:
    """Remove notes from a deck whose front or back field is over ``max_words``.

    Notes are validated and filtered in a single streaming pass, so memory
    grows with the number of flagged notes rather than deck size; the flagged
    notes alone are kept for the pre-deletion snapshot.

    Args:
        config: Deck, word-limit, and connection settings for the run.

    Returns:
        A ``PruneResult`` describing which notes were (or would be) removed.
    """
    client = AnkiClient(config.anki_url)
    card_filter = CardLengthFilter(
        config.max_words, config.front_field, config.back_field, config.language
    )

    note_ids = client.find_notes(search_term("deck", config.deck_name))
    candidates: list[PruneCandidate] = []
    selected: dict[int, AnkiNote] = {}
    checked = 0
    for note in validated_notes(
        client.iter_notes(note_ids),
        required_fields=(config.front_field, config.back_field),
        check_unique=False,
    ):
        checked += 1
        candidate = card_filter._best_for(note)
        if candidate is not None:
            candidates.append(candidate)
            selected[note["noteId"]] = note

    removed_ids = [candidate.note_id for candidate in candidates]

    backup = ""
    if removed_ids and not config.dry_run:
        backup = snapshot_notes(
            list(selected.values()), config.backup_root, "prune"
        )
        client.delete_notes(removed_ids)

    _log_summary(config.deck_name, checked, len(removed_ids), config.dry_run)

    return PruneResult(
        checked=checked,
        removed_ids=removed_ids,
        candidates=candidates,
        backup=backup,
        dry_run=config.dry_run,
    )


__all__ = [
    "CardLengthFilter",
    "PruneCandidate",
    "PruneConfig",
    "PruneResult",
    "prune_long_cards",
]