"""Hanzi-based diagnostics and the library's Mandarin vocabulary analysis."""

from collections import defaultdict
from dataclasses import dataclass, replace

from anki_insights.deduplicate import AnalysisResult, Deduplicator
from anki_insights.notes import AnkiNote
from anki_insights.tokenizers import MandarinTokenizer, Tokenizer

from .bronze import MODELS, ExportNote
from .normalization import DEDUP_TAG, ISSUE_PREFIX, clean_text, normalize_hanzi

DIAGNOSTIC_CODES = {
    "missing_front",
    "missing_back",
    "missing_hanzi",
    "missing_pinyin",
    "missing_english_field",
    "missing_mandarin",
    "wrong_note_type",
    "pinyin_error",
    "duplicate_mandarin",
    "duplicate_indonesian",
    "duplicate_english",
}


def describe_note(note: ExportNote) -> str:
    key = normalize_hanzi(note.hanzi, note.is_html)
    if key:
        return f"Hanzi {key!r} ({note.language.capitalize()}, {note.note_type})"
    front = clean_text(note.front, note.is_html) or "<blank>"
    return f"{note.language.capitalize()} note with missing Hanzi (Front {front!r}, Anki ID {note.note_id})"


@dataclass(frozen=True)
class NoteIssue:
    note_id: int | None
    code: str
    message: str
    blocks_sync: bool = True


class SyncBlocked(ValueError):
    def __init__(self, issues: list[NoteIssue], summary: str = ""):
        self.issues = issues
        messages = list(
            dict.fromkeys(issue.message for issue in issues if issue.blocks_sync)
        )
        super().__init__(
            "Cannot synchronize fields:\n"
            + "\n".join(f"- {message}" for message in messages)
            + ("\n" + summary if summary else "")
        )


def inspect_notes(notes: list[ExportNote]) -> list[NoteIssue]:
    issues = []
    groups: dict[tuple[str, str], list[ExportNote]] = defaultdict(list)
    for note in notes:
        label = describe_note(note)
        if note.note_type != MODELS[note.language]:
            issues.append(
                NoteIssue(
                    note.note_id,
                    "wrong_note_type",
                    f"{label}: use note type {MODELS[note.language]!r}.",
                )
            )
        if note.note_id is None:
            issues.append(
                NoteIssue(
                    None,
                    "missing_note_id",
                    f"{label}: missing live Anki ID; reload from Anki.",
                )
            )
        key = normalize_hanzi(note.hanzi, note.is_html)
        if key:
            groups[(key, note.language)].append(note)
        else:
            issues.append(
                NoteIssue(
                    note.note_id,
                    "missing_hanzi",
                    f"{label}: fill Front (Mandarin) or Hanzi (translation).",
                )
            )
        if note.note_type != MODELS[note.language]:
            continue  # Its fields have a different meaning; diagnose the type first.
        required = [
            ("front", "Front", "missing_front"),
            (
                "back",
                "Back (Indonesian)" if note.language == "mandarin" else "Back",
                "missing_back",
            ),
        ]
        if note.language == "mandarin":
            required += [
                ("english", "English", "missing_english_field"),
                (
                    "pinyin",
                    "Pinyin (automatically generated after blockers are fixed)",
                    "missing_pinyin",
                ),
            ]
        for field, display, code in required:
            if not clean_text(getattr(note, field), note.is_html):
                issues.append(
                    NoteIssue(
                        note.note_id,
                        code,
                        f"{label}: missing {display}; this field must be filled.",
                        note.language == "mandarin" and field != "pinyin",
                    )
                )
    for (key, language), matches in groups.items():
        if len(matches) > 1:
            for note in matches:
                issues.append(
                    NoteIssue(
                        note.note_id,
                        "duplicate_" + language,
                        f"Hanzi {key!r}: {len(matches)} {language.capitalize()} notes share this business key; resolve the duplicate anchors.",
                    )
                )
    for note in notes:
        key = normalize_hanzi(note.hanzi, note.is_html)
        if note.language != "mandarin" and key and (key, "mandarin") not in groups:
            issues.append(
                NoteIssue(
                    note.note_id,
                    "missing_mandarin",
                    f"{describe_note(note)}: no Mandarin anchor exists.",
                    False,
                )
            )
    if not any(note.language == "mandarin" for note in notes):
        issues.append(
            NoteIssue(
                None,
                "missing_mandarin",
                "No Mandarin anchors found; add a 中文 note in the Mandarin deck.",
            )
        )
    return issues


def analyze_mandarin(
    notes: list[ExportNote], tokenizer: Tokenizer | None = None
) -> AnalysisResult:
    ordered = sorted(
        (
            note
            for note in notes
            if note.language == "mandarin"
            and note.note_type == "中文"
            and note.note_id is not None
        ),
        key=lambda note: note.note_id or 0,
    )
    inputs: list[AnkiNote] = [
        {"noteId": note.note_id, "fields": {"Front": {"value": note.front}}}
        for note in ordered
        if note.note_id is not None
    ]
    return Deduplicator(tokenizer or MandarinTokenizer()).analyze(inputs)


def project_dedup(notes: list[ExportNote], result: AnalysisResult) -> list[ExportNote]:
    """Refresh Mandarin's tag and mirror only from unambiguous Hanzi parents."""
    duplicates = set(result.duplicate_ids)
    analyzed = set(result.keep_ids) | duplicates
    parents: dict[str, list[ExportNote]] = defaultdict(list)
    for note in notes:
        key = normalize_hanzi(note.hanzi, note.is_html)
        if note.language == "mandarin" and key:
            parents[key].append(note)
    projected = []
    for note in notes:
        parent_id = note.note_id if note.language == "mandarin" else None
        matches = parents.get(normalize_hanzi(note.hanzi, note.is_html) or "", [])
        if note.language != "mandarin" and len(matches) == 1:
            parent_id = matches[0].note_id
        if parent_id in analyzed:
            tags = set(note.tags.split()) - {DEDUP_TAG}
            if parent_id in duplicates:
                tags.add(DEDUP_TAG)
            note = replace(note, tags=" ".join(sorted(tags)))
        projected.append(note)
    return projected


def project_diagnostics(
    notes: list[ExportNote],
    issues: list[NoteIssue],
) -> list[ExportNote]:
    desired: dict[int | None, set[str]] = defaultdict(set)
    owned = {ISSUE_PREFIX + code for code in DIAGNOSTIC_CODES}
    for issue in issues:
        if issue.code in DIAGNOSTIC_CODES:
            desired[issue.note_id].add(ISSUE_PREFIX + issue.code)
    return [
        replace(
            note,
            tags=" ".join(
                sorted((set(note.tags.split()) - owned) | desired[note.note_id])
            ),
        )
        for note in notes
    ]
