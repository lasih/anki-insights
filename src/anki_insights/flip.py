"""Plan and add independent notes with Front and Back exchanged."""

import unicodedata
from dataclasses import dataclass, field

from . import anki
from .text import front_text, normalize_whitespace


def phrase_key(value: str) -> str:
    text = normalize_whitespace(front_text(value))
    return unicodedata.normalize("NFC", text.casefold())


@dataclass
class FlipPlan:
    target: str
    model: str
    additions: list[dict[str, str]] = field(default_factory=list)
    existing: int = 0
    repeated: int = 0
    empty: int = 0

    def apply(self) -> list[int]:
        created = []
        confirmed = set()
        for group in anki.batches(self.additions):
            notes = [
                {
                    "deckName": self.target,
                    "modelName": self.model,
                    "fields": fields,
                    "options": {
                        "allowDuplicate": False,
                        "duplicateScope": "deck",
                        "duplicateScopeOptions": {
                            "checkChildren": False,
                            "checkAllModels": True,
                        },
                    },
                }
                for fields in group
            ]
            ids = anki.call("addNotes", notes=notes)
            # Some AnkiConnect versions return null for individual failures.
            if not isinstance(ids, list):
                raise anki.AnkiError(
                    "Invalid addNotes response. Check Anki before rerunning."
                )
            confirmed.update(nid for nid in ids if type(nid) is int and nid > 0)
            if len(ids) != len(group) or len(confirmed) != len(created) + len(group):
                raise anki.AnkiError(
                    f"Anki confirmed {len(confirmed)} of {len(self.additions)} additions. "
                    "Check the destination and rerun to add missing phrases."
                )
            created.extend(ids)
        return created


def _check_decks(source, target):
    if source == target:
        raise ValueError("Choose different source and destination decks")
    decks = anki.call("deckNames")
    for deck in (source, target):
        if deck not in decks:
            raise ValueError(f"Deck {deck!r} does not exist in Anki")


def _plan(
    target, source_notes, destination, default_model="Basic", required_field=None
):
    existing, models, suffixed = set(), set(), set()
    for note in destination:
        existing.add(phrase_key(anki.field_value(note, "Front")))
        if required_field:
            anki.field_value(note, required_field)
        if not isinstance(note.get("modelName"), str) or not note["modelName"]:
            raise anki.AnkiError(f"Missing note type for note {note['noteId']}")
        models.add(note["modelName"])
        if note["modelName"].startswith(default_model + "-"):
            suffixed.add(note["noteId"])
    model = models.pop() if len(models) == 1 else default_model
    plan = FlipPlan(target, model)
    pending = set()
    for note in source_notes:
        front, back = anki.field_value(note, "Back"), anki.field_value(note, "Front")
        key = phrase_key(front)
        if not key or not phrase_key(back):
            plan.empty += 1
        elif key in existing:
            plan.existing += 1
        elif key in pending:
            plan.repeated += 1
        else:
            pending.add(key)
            plan.additions.append({"Front": front, "Back": back})

    if plan.additions:
        try:
            fields = anki.call("modelFieldNames", modelName=model)
        except anki.AnkiError as exc:
            if (
                model == default_model
                or not suffixed
                or "model was not found" not in str(exc)
                or not anki.confirmed_model(target, model, default_model, suffixed)
            ):
                raise
            plan.model = model = default_model
            fields = anki.call("modelFieldNames", modelName=model)
        templates = anki.call("modelTemplates", modelName=model)
        if (
            not isinstance(fields, list)
            or fields[:1] != ["Front"]
            or "Back" not in fields
            or not isinstance(templates, dict)
            or len(templates) != 1
        ):
            raise ValueError(
                f"Flipping requires a single-card note type with Front first "
                f"and a Back field. Check {model!r} in {target}."
            )
        if required_field and required_field not in fields:
            raise ValueError(f"{model!r} in {target} needs a {required_field} field")
    return plan


def plan_flip(source: str, target: str, default_model: str = "Basic") -> FlipPlan:
    _check_decks(source, target)
    return _plan(
        target,
        anki.iter_notes_in_deck(source),
        anki.iter_notes_in_deck(target),
        default_model,
    )


def sync_pair(
    first: str, second: str, dry_run: bool, *, profiles=None, generate_fields=True
):
    """Plan both directions from the same original notes before writing either."""
    _check_decks(first, second)
    notes = {deck: anki.notes_in_deck(deck) for deck in (first, second)}
    for deck, group in notes.items():
        for note in group:
            anki.note_tags(note, deck)
    profiles = profiles or {}
    plans = []
    for source, target in ((first, second), (second, first)):
        rules = profiles.get(target)
        generated = rules.generated_field if rules and generate_fields else None
        plans.append(
            _plan(
                target,
                notes[source],
                notes[target],
                rules.default_model if rules else "Basic",
                generated.name if generated else None,
            )
        )
    known_ids = {note["noteId"] for group in notes.values() for note in group}
    for plan in plans:
        destination = notes[plan.target]
        rules = profiles.get(plan.target)
        if dry_run:
            # Preview new notes in creation order, after every existing note.
            start = max((n["noteId"] for n in destination), default=0) + 1
            ids = range(start, start + len(plan.additions))
        else:
            ids = plan.apply()
            if not known_ids.isdisjoint(ids):
                raise anki.AnkiError(
                    "Anki returned an existing note ID for a new card. Check the destination before rerunning."
                )
            known_ids.update(ids)
        for nid, fields in zip(ids, plan.additions, strict=True):
            if generate_fields and rules and rules.generated_field:
                fields = {**fields, rules.generated_field.name: ""}
            destination.append(
                {
                    "noteId": nid,
                    "modelName": plan.model,
                    "fields": {
                        name: {"value": value} for name, value in fields.items()
                    },
                    "tags": [],
                }
            )
    return notes, {plan.target: len(plan.additions) for plan in plans}
