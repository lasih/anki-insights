"""Select a small vocabulary-building sequence from candidate notes."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .collection import require_fields, validate_notes
from .deduplicate import AnkiNote
from .text import visible_text
from .tokenizers import Tokenizer


@dataclass(frozen=True)
class StudyItem:
    note_id: int
    text: str
    translation: str
    new_tokens: list[str]


@dataclass(frozen=True)
class StudyPlan:
    items: list[StudyItem]
    initial_vocabulary_size: int
    introduced_tokens: list[str]
    remaining_candidates: int

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": 1, **asdict(self)}


def plan_study(
    candidates: list[AnkiNote],
    reference_notes: list[AnkiNote],
    tokenizer: Tokenizer,
    *,
    limit: int = 10,
    max_new_tokens: int = 1,
    front_field: str = "Front",
    back_field: str = "Back",
) -> StudyPlan:
    """Greedily choose short prompts with 1..max_new_tokens unseen tokens.

    Vocabulary in the reference is assumed familiar for planning purposes.
    After each selection, its tokens become available to subsequent selections.
    This is a suggested sequence, not evidence of mastery or a scheduler.
    Ties retain input order. Candidates without translations are skipped.
    """
    if limit < 1 or max_new_tokens < 1:
        raise ValueError("limit and max_new_tokens must be positive")
    validate_notes(candidates)
    validate_notes(reference_notes)
    require_fields(candidates, front_field)
    require_fields(reference_notes, front_field)
    known: set[str] = set()
    for note in reference_notes:
        known.update(
            tokenizer.tokenize(visible_text(note["fields"][front_field]["value"]))
        )
    original = set(known)
    pending = []
    for note in candidates:
        text = visible_text(note["fields"][front_field]["value"])
        back = visible_text(note["fields"].get(back_field, {"value": ""})["value"])
        if text and back:
            pending.append((note["noteId"], text, back, tokenizer.tokenize(text)))
    selected: list[StudyItem] = []
    while pending and len(selected) < limit:
        eligible = [
            (len(tokens - known), len(text), index)
            for index, (_, text, _, tokens) in enumerate(pending)
            if 0 < len(tokens - known) <= max_new_tokens
        ]
        if not eligible:
            break
        _, _, index = min(eligible)
        note_id, text, back, tokens = pending.pop(index)
        selected.append(StudyItem(note_id, text, back, sorted(tokens - known)))
        known.update(tokens)
    return StudyPlan(
        selected,
        len(original),
        sorted(known - original),
        len(candidates) - len(selected),
    )
