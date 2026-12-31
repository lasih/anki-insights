"""Plan one deck's maintenance from its original and newly flipped notes."""

from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

from . import anki
from .config import (
    EXPORT_VOCABULARY,
    MINIMIZE,
    REGENERATE_NOTE_FIELDS,
    STEPS,
    UPDATE_DUPLICATE_TAGS,
    canonical_step_names,
    check_input_paths,
    validate_code,
)
from .frequency.plan import FrequencyPlan
from .frequency.quality import Preferences
from .languages import profile
from .priority import DEFAULT_PRIORITY_TAGS, Priority
from .reports import write_report
from .text import front_text
from .tokenizers import words, words_many

TAG = "!DUPLICATED"


class EmptyDeckError(ValueError):
    """There are no notes directly in this deck."""


def tokens(text, language):
    return words(front_text(text), language)


def write_words(path, values):
    write_report(path, (f"{word}\n" for word in values))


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

    def check_duplicate(self, note, current, priority):
        nid = note["noteId"]
        # Anki preserves the first spelling of a tag, but matches it without case.
        tagged = any(tag.casefold() == TAG.casefold() for tag in note["tags"])
        if not current and priority == Priority.REGULAR:
            self.problems.append(
                f"{nid}: Front has no words; duplicate tag left unchanged"
            )
            self.duplicates += tagged
            return
        duplicate = priority == Priority.REGULAR and current <= self.words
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

    def apply(self, frequency=None):
        if frequency:
            for action, tag, ids in frequency.tag_changes():
                for group in anki.batches(ids):
                    anki.call(action, notes=group, tags=tag)
        for action, ids in (("addTags", self.add), ("removeTags", self.remove)):
            for group in anki.batches(ids):
                anki.call(action, notes=group, tags=TAG)
        anki.update_fields(self.updates)


def _note_groups(deck, notes, minimize):
    """Regular comparisons need all fronts. Selection uses per-note batches."""
    if notes is None and minimize:
        stream = anki.iter_notes_in_deck(deck)
        while group := list(islice(stream, 500)):
            yield group
        return
    if notes is None:
        notes = anki.notes_in_deck(deck)
    ordered = sorted(notes, key=lambda n: n["noteId"])
    if minimize:
        yield from anki.batches(ordered)
    elif ordered:
        yield ordered


def _priorities(deck, group, priority_tags):
    priorities = {}
    for note in group:
        tags = anki.note_tags(note, deck)
        if tags and priority_tags is not None:
            priority = priority_tags.classify(tags)
            if priority != Priority.REGULAR:
                priorities[note["noteId"]] = priority
    return priorities


def _validated_fronts(group, generated):
    fronts = []
    for note in group:
        fronts.append(front_text(anki.field_value(note, "Front")))
        anki.field_value(note, "Back")
        if generated:
            anki.field_value(note, generated.name)
    return fronts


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
    frequency_selection=None,
    priority_tags=DEFAULT_PRIORITY_TAGS,
):
    code = export_code or language
    validate_code(code)
    steps = canonical_step_names(steps)
    minimizing = MINIMIZE in steps
    if minimizing and UPDATE_DUPLICATE_TAGS in steps:
        raise ValueError("Choose one tagging strategy per workflow")
    output = Path(output).expanduser()
    check_input_paths(
        [compare_file],
        output,
        [code] if EXPORT_VOCABULARY in steps else (),
        [code] if compare_file or source_words is not None else (),
        [code] if minimizing else (),
    )
    rules = profile(language)
    generated = rules.generated_field if REGENERATE_NOTE_FIELDS in steps else None
    if compare_file and source_words is None:
        source_words = compare(compare_file, language)
    prefs = frequency_selection or Preferences()
    frequency = (
        FrequencyPlan(language, rules, source_words, prefs, priority_tags)
        if minimizing
        else None
    )

    plan = Maintenance()
    convert = generated.make_converter() if generated else None
    reviewed = None
    total = 0
    dedup = UPDATE_DUPLICATE_TAGS in steps
    rank_notes = dedup or (generated is not None and priority_tags.foundation)
    for group in _note_groups(deck, notes, minimizing):
        total += len(group)
        priorities = {}
        if minimizing or rank_notes:
            priorities = _priorities(deck, group, priority_tags if rank_notes else None)
        if dedup and priorities:
            # One full deck, already in ID order. Keep that order within each tier.
            group.sort(
                key=lambda note: priorities.get(note["noteId"], Priority.REGULAR)
            )
        fronts = _validated_fronts(group, generated)
        plan.problems.extend(rules.review_fronts(fronts))
        written = words_many(fronts, language)
        if frequency:
            written = list(written)
            if (
                reviewed is None
                and prefs.prefer_reviewed_cards
                and any(n.get("cards") for n in group)
            ):
                reviewed = anki.reviewed_cards(deck)
            frequency.collect(group, fronts, written, reviewed or set())
        for note, current in zip(group, written, strict=True):
            priority = priorities.get(note["noteId"], Priority.REGULAR)
            if dedup:
                plan.check_duplicate(note, current, priority)
            else:
                plan.words.update(current)
            if generated:
                if priority_tags.foundation and any(
                    tag.casefold() == "foundation" for tag in note["tags"]
                ):
                    plan.ready += bool(anki.field_value(note, generated.name))
                else:
                    plan.generate(note, generated.name, convert)
    if not total:
        raise EmptyDeckError(f"No notes found in deck {deck!r}.")

    missing = None
    if source_words is not None:
        if frequency:
            covered = frequency.finish()
            plan.problems.extend(frequency.review_examples())
        else:
            covered = rules.comparison_forms(
                fronts, frozenset(plan.words), set(source_words)
            )
        ordered = (
            source_words if isinstance(source_words, list) else sorted(source_words)
        )
        missing = [word for word in ordered if word not in covered]
    if not dry_run:
        if frequency:
            frequency.write(output / f"{code}_frequency.jsonl")
        if EXPORT_VOCABULARY in steps:
            write_words(output / f"{code}_words.txt", sorted(plan.words))
        if missing is not None:
            write_words(output / f"{code}_missing.txt", missing)
        plan.apply(frequency)
    result = {
        "notes": total,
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
    if frequency:
        result["frequency"] = frequency.summary
    return result
