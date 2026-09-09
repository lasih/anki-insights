"""Read-only vocabulary coverage and note-quality analysis."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from typing import Any

from .collection import require_fields, validate_notes
from .deduplicate import AnalysisResult, AnkiNote, Deduplicator
from .text import count_words, visible_text
from .tokenizers import Tokenizer


@dataclass(frozen=True)
class NoteInsight:
    note_id: int
    text: str
    translation: str
    tokens: list[str]
    new_tokens: list[str]
    issues: list[str]
    word_count: int


@dataclass(frozen=True)
class DeckInsights:
    title: str
    language: str
    total_notes: int
    vocabulary_size: int
    reference_vocabulary_size: int
    covered_vocabulary: int
    novel_vocabulary: list[str]
    token_frequency: dict[str, int]
    exact_groups: list[list[int]]
    issue_counts: dict[str, int]
    notes: list[NoteInsight]
    deduplication: AnalysisResult

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["deduplication"]["seen_tokens"] = sorted(self.deduplication.seen_tokens)
        result["schema_version"] = 1
        return result


def _missing_mandarin_audio(note: AnkiNote, language: str) -> bool:
    return language.lower() in {"zh", "cn", "chinese", "mandarin"} and not any(
        "[sound:" in f["value"] or "<audio" in f["value"].lower()
        for f in note["fields"].values()
    )


def analyze_deck(
    notes: list[AnkiNote],
    tokenizer: Tokenizer,
    *,
    title: str = "Deck insights",
    language: str = "en",
    front_field: str = "Front",
    back_field: str = "Back",
    max_words: int = 20,
    reference_notes: list[AnkiNote] | None = None,
) -> DeckInsights:
    """Audit notes in input order. Coverage means presence, never mastery.

    Audits use visible text; ``deduplication`` retains the legacy normalization
    and greedy vocabulary-coverage rule. Exact groups ignore case/whitespace.
    """
    if max_words < 1:
        raise ValueError("max_words must be positive")
    validate_notes(notes)
    require_fields(notes, front_field)
    reference = reference_notes or []
    validate_notes(reference)
    require_fields(reference, front_field)
    known: set[str] = set()
    for note in reference:
        known.update(
            tokenizer.tokenize(visible_text(note["fields"][front_field]["value"]))
        )
    seen = set(known)
    frequency: Counter[str] = Counter()
    issues: Counter[str] = Counter()
    groups: dict[str, list[int]] = defaultdict(list)
    details: list[NoteInsight] = []
    for note in notes:
        fields = note["fields"]
        raw = fields[front_field]["value"]
        text = visible_text(raw)
        translation = visible_text(fields.get(back_field, {"value": ""})["value"])
        tokens = tokenizer.tokenize(text) if text else set()
        new = tokens - seen
        seen.update(tokens)
        frequency.update(tokens)
        flags = []
        if not text:
            flags.append("empty_text")
        elif not tokens:
            flags.append("no_language_tokens")
        if not translation:
            flags.append("missing_translation")
        length = count_words(raw, language)
        if length > max_words:
            flags.append("long_prompt")
        flags.extend(
            ["identical_sides"]
            if text and text.casefold() == translation.casefold()
            else []
        )
        if _missing_mandarin_audio(note, language):
            flags.append("missing_audio")
        issues.update(flags)
        if text:
            groups[text.casefold()].append(note["noteId"])
        details.append(
            NoteInsight(
                note["noteId"],
                text,
                translation,
                sorted(tokens),
                sorted(new),
                flags,
                length,
            )
        )
    vocabulary = set(frequency)
    return DeckInsights(
        title,
        language,
        len(notes),
        len(vocabulary),
        len(known),
        len(vocabulary & known),
        sorted(vocabulary - known),
        dict(sorted(frequency.items(), key=lambda p: (-p[1], p[0]))),
        [ids for ids in groups.values() if len(ids) > 1],
        dict(sorted(issues.items())),
        details,
        Deduplicator(tokenizer, front_field).analyze(notes),
    )
