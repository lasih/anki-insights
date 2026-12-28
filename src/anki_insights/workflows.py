"""Plan one deck's maintenance from its original and newly flipped notes."""

from dataclasses import dataclass, field
from pathlib import Path

from . import anki
from .config import (
    EXPORT_VOCABULARY,
    REGENERATE_NOTE_FIELDS,
    STEPS,
    UPDATE_DUPLICATE_TAGS,
    canonical_step_names,
    check_input_paths,
    validate_code,
)
from .languages import profile
from .text import front_text
from .tokenizers import words, words_many

TAG = "!DUPLICATED"


def tokens(text, language):
    return words(front_text(text), language)


def write_words(path, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{word}\n" for word in values), encoding="utf-8")


def compare(path, language):
    text = Path(path).expanduser().read_text(encoding="utf-8-sig")
    return profile(language).read_source(text)


@dataclass
class Maintenance:
    words: set[str] = field(default_factory=set)
    add: list[int] = field(default_factory=list)
    remove: list[int] = field(default_factory=list)
    updates: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    duplicates: int = 0
    ready: int = 0

    def check_duplicate(self, note, current):
        nid = note["noteId"]
        # Anki preserves the first spelling of a tag, but matches it without case.
        tagged = any(tag.casefold() == TAG.casefold() for tag in note["tags"])
        if not current:
            self.problems.append(
                f"{nid}: Front has no words; duplicate tag left unchanged"
            )
            self.duplicates += tagged
            return
        duplicate = current <= self.words
        self.duplicates += duplicate
        if duplicate != tagged:
            (self.add if duplicate else self.remove).append(nid)
        self.words.update(current)

    def generate(self, note, name, convert):
        nid = note["noteId"]
        try:
            value = convert(note["fields"]["Front"]["value"])
            if not value:
                self.problems.append(f"{nid}: no {name.lower()} generated")
        except ValueError as exc:
            self.problems.append(f"{nid}: {exc}")
            value = ""
        self.ready += bool(value)
        if value != note["fields"][name]["value"]:
            self.updates.append({"id": nid, "fields": {name: value}})

    def apply(self):
        for action, ids in (("addTags", self.add), ("removeTags", self.remove)):
            for group in anki.batches(ids):
                anki.call(action, notes=group, tags=TAG)
        for update in self.updates:
            anki.call("updateNoteFields", note=update)


def process(
    deck,
    language,
    output,
    dry_run=False,
    compare_file=None,
    notes=None,
    *,
    source_words=None,
    steps=STEPS,
    export_code=None,
):
    code = export_code or language
    validate_code(code)
    steps = canonical_step_names(steps)
    output = Path(output).expanduser()
    check_input_paths(
        [compare_file],
        output,
        [code] if EXPORT_VOCABULARY in steps else (),
        [code] if compare_file or source_words is not None else (),
    )
    if notes is None:
        notes = anki.notes_in_deck(deck)
    if not notes:
        raise ValueError(f"No notes found in deck {deck!r}.")
    rules = profile(language)
    generated = rules.generated_field if REGENERATE_NOTE_FIELDS in steps else None
    if compare_file and source_words is None:
        source_words = compare(compare_file, language)

    plan = Maintenance()
    convert = generated.make_converter() if generated else None
    notes = sorted(notes, key=lambda n: n["noteId"])
    fronts = []
    for note in notes:
        fronts.append(front_text(anki.field_value(note, "Front")))
        anki.field_value(note, "Back")
        if generated:
            anki.field_value(note, generated.name)
        if UPDATE_DUPLICATE_TAGS in steps and (
            not isinstance(note.get("tags"), (list, tuple))
            or not all(isinstance(tag, str) for tag in note["tags"])
        ):
            raise anki.AnkiError(f"Invalid tags on note {note['noteId']} in {deck}")
    plan.problems.extend(rules.review_fronts(fronts))
    for note, current in zip(notes, words_many(fronts, language), strict=True):
        if UPDATE_DUPLICATE_TAGS in steps:
            plan.check_duplicate(note, current)
        else:
            plan.words.update(current)
        if generated:
            plan.generate(note, generated.name, convert)

    missing = None
    if source_words is not None:
        covered = rules.comparison_forms(
            fronts, frozenset(plan.words), set(source_words)
        )
        ordered = (
            source_words if isinstance(source_words, list) else sorted(source_words)
        )
        missing = [word for word in ordered if word not in covered]
    if not dry_run:
        plan.apply()
        if EXPORT_VOCABULARY in steps:
            write_words(output / f"{code}_words.txt", sorted(plan.words))
        if missing is not None:
            write_words(output / f"{code}_missing.txt", missing)
    result = {
        "notes": len(notes),
        "words": len(plan.words),
        "duplicates": plan.duplicates if UPDATE_DUPLICATE_TAGS in steps else None,
        "tagged": len(plan.add),
        "untagged": len(plan.remove),
        "missing": len(missing) if missing is not None else None,
        "problems": plan.problems,
    }
    if generated:
        result["field_updates"] = len(plan.updates)
        result["field_ready"] = plan.ready
    return result
