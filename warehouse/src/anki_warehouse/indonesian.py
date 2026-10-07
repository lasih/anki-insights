"""Indonesian anchors and their English inverses, independent of Hanzi sync."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import unicodedata
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from anki_insights.anki import AnkiClient, AnkiClientError, deck_query
from anki_insights.deduplicate import AnalysisResult, Deduplicator, export_csv
from anki_insights.iterables import batches
from anki_insights.storage import atomic_text
from anki_insights.tokenizers import IndonesianTokenizer

from .locking import path_lock
from .normalization import DEDUP_TAG, clean_text

SOURCE_DECK = "🇮🇩"
TARGET_DECK = "🇮🇩::🇦🇺"
MODEL = "Lang::Indonesian"
LEGACY_SOURCE_TAG_PREFIX = "anki_insights::indonesian::source::"
ISSUE_PREFIX = "anki_insights::indonesian::quality::"
ORPHAN_TAG = ISSUE_PREFIX + "missing_source"
QUALITY_CODES = {
    "wrong_note_type",
    "wrong_schema",
    "missing_front",
    "missing_back",
    "invalid_source_link",
    "duplicate_source",
    "duplicate_source_link",
    "ambiguous_counterpart",
    "stale_source_link",
    "invalid_source",
    "invalid_counterpart",
    "missing_source",
    "duplicate_sequence",
    "sequence_conflict",
    # Clear names used by the first diagnostic implementation on the next run.
    "invalid_fields",
    "unexpected_source_link",
    "source_needs_review",
}
QUALITY_TAGS = {ISSUE_PREFIX + code for code in QUALITY_CODES}


def _readable(value: str) -> bool:
    text = clean_text(value, True) or ""
    return any(
        char.isprintable()
        and not char.isspace()
        and not unicodedata.category(char).startswith(("C", "M"))
        for char in text
    )


@dataclass(frozen=True)
class Note:
    note_id: int
    front: str
    back: str
    sequence: str
    tags: tuple[str, ...]
    writable: bool = True
    note_type: str = MODEL
    raw_fields: Any = None


@dataclass(frozen=True)
class Issue:
    note_id: int
    code: str
    message: str


@dataclass(frozen=True)
class State:
    fields: dict[str, str]
    children: tuple[str, ...]
    target_exists: bool
    sources: tuple[Note, ...]
    english: tuple[Note, ...]
    schema_names: tuple[str, ...]


@dataclass(frozen=True)
class Change:
    note_id: int
    fields: dict[str, str]
    add_tags: list[str]
    remove_tags: list[str]


@dataclass(frozen=True)
class Plan:
    changes: list[Change]
    additions: list[dict[str, Any]]
    sources: tuple[Note, ...]
    english: tuple[Note, ...]
    analysis: AnalysisResult
    matched: int
    orphans: int
    issues: list[Issue]
    skipped: int
    bindings: dict[int, int]
    renumber: dict[int, str]


@dataclass(frozen=True)
class SequenceMove:
    note_id: int
    source_id: int
    before: str
    after: str


@dataclass(frozen=True)
class IndonesianSyncResult:
    sources: int
    matched: int
    created: int
    updated: int
    duplicates: int
    orphans: int
    dry_run: bool
    run_dir: Path
    issues: int = 0
    flagged: int = 0
    skipped: int = 0


def _write_json(path: Path, value: Any) -> None:
    with atomic_text(path) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _fetch(client: AnkiClient, source: str, target: str) -> dict[str, Any]:
    names = client.deck_names()
    if source not in names:
        raise ValueError(f"Indonesian source deck {source!r} does not exist")
    children = sorted(
        {
            source + "::" + name[len(source) + 2 :].split("::", 1)[0]
            for name in names
            if name.startswith(source + "::")
        }
    )
    # deck: includes descendants. Excluding each immediate child leaves only
    # notes in the parent, including when English has further subdecks.
    source_query = " ".join(
        [deck_query(source), *("-" + deck_query(child) for child in children)]
    )
    source_ids = client.find_notes(source_query)
    english_ids = client.find_notes(deck_query(target)) if target in names else []
    if len(set(source_ids)) != len(source_ids) or len(set(english_ids)) != len(
        english_ids
    ):
        raise ValueError("Anki returned duplicate note IDs; reload from Anki")
    if set(source_ids) & set(english_ids):
        raise ValueError("A note belongs to both source and English decks; separate it")
    sources = list(client.iter_notes(sorted(source_ids)))
    english = list(client.iter_notes(sorted(english_ids)))
    for ids, notes in ((source_ids, sources), (english_ids, english)):
        if len(notes) != len(ids) or {note.get("noteId") for note in notes} != set(ids):
            raise ValueError(
                "Anki returned missing or mismatched notes; reload from Anki"
            )
    return {
        "fields": client.model_field_names(MODEL),
        "children": children,
        "target_exists": target in names,
        "sources": sources,
        "english": english,
    }


def _state(raw: dict[str, Any]) -> State:
    names = raw["fields"]
    fields = {name.casefold(): name for name in names}
    schema_valid = len(fields) == len(names) and set(fields) == {
        "front",
        "back",
        "sequence",
    }
    parsed: dict[str, tuple[Note, ...]] = {}
    for role in ("sources", "english"):
        notes = []
        for raw_note in raw[role]:
            note_id = raw_note["noteId"]
            raw_fields = raw_note.get("fields")
            model = raw_note.get("modelName")
            if (
                not isinstance(model, str)
                or not isinstance(raw_fields, dict)
                or any(
                    not isinstance(name, str)
                    or not isinstance(field, dict)
                    or not isinstance(field.get("value"), str)
                    for name, field in raw_fields.items()
                )
            ):
                raise ValueError(
                    f"Anki returned invalid fields or note type for note {note_id}"
                )
            writable = model == MODEL and schema_valid and set(raw_fields) == set(names)
            actual: dict[str, list[str]] = defaultdict(list)
            for name, field in raw_fields.items():
                actual[name.casefold()].append(field["value"])
            values = {
                key: actual[key][0] if len(actual[key]) == 1 else ""
                for key in ("front", "back", "sequence")
            }
            tags = raw_note.get("tags")
            if not isinstance(tags, list) or any(
                not isinstance(tag, str) for tag in tags
            ):
                raise ValueError(f"Anki returned invalid tags for note {note_id}")
            notes.append(
                Note(
                    note_id,
                    **values,
                    tags=tuple(sorted(set(tags))),
                    writable=writable,
                    note_type=model,
                    raw_fields=None if writable else raw_fields,
                )
            )
        parsed[role] = tuple(notes)
    return State(
        fields,
        tuple(raw["children"]),
        raw["target_exists"],
        **parsed,
        schema_names=tuple(names),
    )


def _pair(note: Note, *, inverted: bool = False) -> tuple[str, str]:
    front = clean_text(note.front, True) or ""
    back = clean_text(note.back, True) or ""
    return (back, front) if inverted else (front, back)


def _sequence_key(value: str) -> str | None:
    text = clean_text(value, True) or ""
    if not text.isascii() or not text.isdecimal():
        return None
    return text.lstrip("0") or None


def _user_tags(note: Note) -> set[str]:
    return {
        tag
        for tag in note.tags
        if tag not in QUALITY_TAGS and not tag.startswith(LEGACY_SOURCE_TAG_PREFIX)
    }


def _changes(
    before: State, sources: tuple[Note, ...], english: tuple[Note, ...]
) -> list[Change]:
    changes = []
    for old, new in zip(
        (*before.sources, *before.english), (*sources, *english), strict=True
    ):
        fields = {
            before.fields[name]: getattr(new, name)
            for name in ("front", "back", "sequence")
            if getattr(old, name) != getattr(new, name)
        }
        add = sorted(set(new.tags) - set(old.tags))
        remove = sorted(set(old.tags) - set(new.tags))
        if fields or add or remove:
            changes.append(Change(old.note_id, fields, add, remove))
    return changes


def _build_plan(
    state: State, target: str, recovery_issues: list[Issue] | None = None
) -> Plan:
    issues = {(issue.note_id, issue.code): issue for issue in recovery_issues or []}
    by_id = {note.note_id: note for note in state.sources}

    def flag(note: Note, code: str, message: str) -> None:
        role = "Indonesian" if note.note_id in by_id else "English"
        issues[(note.note_id, code)] = Issue(
            note.note_id, code, f"{role} note {note.note_id}: {message}"
        )

    source_keys: dict[str, list[Note]] = defaultdict(list)
    english_keys: dict[str, list[Note]] = defaultdict(list)
    source_pairs: dict[tuple[str, str], list[Note]] = defaultdict(list)
    for note in (*state.sources, *state.english):
        if note.note_type != MODEL:
            flag(note, "wrong_note_type", f"use note type {MODEL!r}.")
        elif not note.writable:
            flag(note, "wrong_schema", "expected exactly Front, Back, Sequence fields.")
        key = _sequence_key(note.sequence)
        if key:
            (source_keys if note.note_id in by_id else english_keys)[key].append(note)
    for source in state.sources:
        if _readable(source.front) and _readable(source.back):
            source_pairs[_pair(source)].append(source)
        for key, language in (("front", "Indonesian"), ("back", "English")):
            if not _readable(getattr(source, key)):
                flag(
                    source,
                    "missing_" + key,
                    f"fill {state.fields.get(key, key.capitalize())} with readable {language} text.",
                )

    # Bind the old business keys before allocating new numbers. Reusing a gap
    # must never assign the deleted note's English review history to a survivor.
    candidates: dict[int, list[Note]] = defaultdict(list)
    assigned: set[int] = set()
    ambiguous_english: set[int] = set()
    for key in source_keys.keys() | english_keys.keys():
        sources = source_keys.get(key, [])
        targets = english_keys.get(key, [])
        if len(sources) > 1 or len(targets) > 1:
            for note in (*sources, *targets):
                flag(
                    note,
                    "duplicate_sequence",
                    f"Sequence {key} identifies multiple notes in one deck; review the duplicates.",
                )
            ambiguous_english.update(note.note_id for note in targets if sources)
        if len(sources) == 1:
            candidates[sources[0].note_id].extend(targets)
            assigned.update(note.note_id for note in targets)

    # Visible text is only an initialization fallback when a side has no key.
    # Two populated, different Sequence values describe different records.
    orphans = []
    for english in state.english:
        if english.note_id in assigned or english.note_id in ambiguous_english:
            continue
        matches = [
            source
            for source in source_pairs.get(_pair(english, inverted=True), [])
            if not _sequence_key(english.sequence) or not _sequence_key(source.sequence)
        ]
        if not matches:
            orphans.append(english)
        elif len(matches) > 1:
            flag(
                english,
                "ambiguous_counterpart",
                "the reversed field pair matches multiple unnumbered sources.",
            )
            ambiguous_english.add(english.note_id)
            for source in matches:
                flag(
                    source,
                    "ambiguous_counterpart",
                    "an unnumbered English counterpart matches multiple sources.",
                )
        else:
            candidates[matches[0].note_id].append(english)
            assigned.add(english.note_id)

    linked: dict[int, Note] = {}
    frozen: set[int] = set()
    for source_id, targets in candidates.items():
        if len(targets) > 1:
            frozen.add(source_id)
            flag(
                by_id[source_id],
                "ambiguous_counterpart",
                "multiple English counterparts need review.",
            )
            for english in targets:
                ambiguous_english.add(english.note_id)
                flag(
                    english,
                    "ambiguous_counterpart",
                    "multiple English counterparts share this source's key.",
                )
        elif targets:
            linked[source_id] = targets[0]
            if (
                not targets[0].writable
                or (targets[0].note_id, "sequence_conflict") in issues
            ):
                frozen.add(source_id)
                flag(
                    by_id[source_id],
                    "invalid_counterpart",
                    "the English counterpart needs its fields or Sequence repaired.",
                )
    frozen.update(
        note_id
        for note_id, code in issues
        if note_id in by_id
        and code
        in {
            "wrong_note_type",
            "wrong_schema",
            "duplicate_sequence",
            "ambiguous_counterpart",
            "sequence_conflict",
        }
    )
    # Retain possible unnumbered counterparts instead of creating duplicate
    # inversions when their schema or initialization match needs review.
    retained = deque(
        english for english in state.english if english.note_id in ambiguous_english
    )
    visited: set[int] = set()
    while retained:
        english = retained.popleft()
        if english.note_id in visited:
            continue
        visited.add(english.note_id)
        for source in source_pairs.get(_pair(english, inverted=True), []):
            if source.note_id in frozen or (
                _sequence_key(source.sequence)
                and _sequence_key(english.sequence)
                and _sequence_key(source.sequence) != _sequence_key(english.sequence)
            ):
                continue
            frozen.add(source.note_id)
            flag(
                source,
                "ambiguous_counterpart",
                "a retained unnumbered English note needs review before inversion.",
            )
            counterpart = linked.get(source.note_id)
            if counterpart is not None:
                retained.append(counterpart)

    skipped = {note_id for note_id, _ in issues if note_id in by_id}
    for source_id, counterpart in linked.items():
        if source_id in skipped:
            flag(
                counterpart,
                "invalid_source",
                "its source needs review; Front and Back kept unchanged.",
            )
    for english in orphans:
        flag(
            english,
            "missing_source",
            "no live source with this Sequence; content kept unchanged.",
        )

    # Conflicting keys are kept for review. Other groups avoid those keys until
    # the conflict is fixed; a healthy deck gets a contiguous creation-order run.
    reserved = {
        key
        for note in (*state.sources, *state.english)
        if (
            not note.writable
            or note.note_id in frozen
            or note.note_id in ambiguous_english
            or (note.note_id, "sequence_conflict") in issues
        )
        and (key := _sequence_key(note.sequence))
    }
    renumber: dict[int, str] = {}
    rank = 1
    width = max(6, len(str(len(state.sources))))
    for source in state.sources:
        if not source.writable or source.note_id in frozen:
            continue
        while str(rank) in reserved:
            rank += 1
        renumber[source.note_id] = str(rank).zfill(width)
        rank += 1
    analysis = Deduplicator(IndonesianTokenizer()).analyze(
        [
            {"noteId": note.note_id, "fields": {"Front": {"value": note.front}}}
            for note in state.sources
            if note.writable
        ]
    )
    duplicates = set(analysis.duplicate_ids)
    expected_sources = []
    expected_english = {note.note_id: note for note in state.english}
    additions: list[dict[str, Any]] = []
    for source in state.sources:
        tags = _user_tags(source)
        if source.writable:
            tags.discard(DEDUP_TAG)
            if source.note_id in duplicates:
                tags.add(DEDUP_TAG)
        sequence = renumber.get(source.note_id, source.sequence)
        expected_sources.append(
            replace(source, sequence=sequence, tags=tuple(sorted(tags)))
        )
        counterpart = linked.get(source.note_id)
        if counterpart is not None:
            target_tags = _user_tags(counterpart)
            if source.writable and counterpart.writable:
                target_tags.discard(DEDUP_TAG)
                if source.note_id in duplicates:
                    target_tags.add(DEDUP_TAG)
            after = replace(counterpart, tags=tuple(sorted(target_tags)))
            if source.note_id in renumber:
                after = replace(after, sequence=sequence)
            if source.note_id not in skipped:
                after = replace(after, front=source.back, back=source.front)
            expected_english[counterpart.note_id] = after
        elif source.note_id not in skipped:
            additions.append(
                {
                    "deckName": target,
                    "modelName": MODEL,
                    "fields": {
                        state.fields["front"]: source.back,
                        state.fields["back"]: source.front,
                        state.fields["sequence"]: sequence,
                    },
                    "tags": sorted(tags),
                    "options": {"allowDuplicate": True},
                }
            )
    for english in orphans:
        if english.writable and (english.note_id, "sequence_conflict") not in issues:
            expected_english[english.note_id] = replace(english, sequence="")
    for english in expected_english.values():
        if english.writable:
            for key in ("front", "back"):
                if not _readable(getattr(english, key)):
                    flag(
                        english,
                        "missing_" + key,
                        f"fill {state.fields[key]} with readable text.",
                    )
    desired: dict[int, set[str]] = defaultdict(set)
    for issue in issues.values():
        desired[issue.note_id].add(ISSUE_PREFIX + issue.code)

    def flagged(note: Note) -> Note:
        return replace(
            note, tags=tuple(sorted(_user_tags(note) | desired[note.note_id]))
        )

    final_sources = tuple(flagged(note) for note in expected_sources)
    final_english = tuple(
        flagged(expected_english[note.note_id]) for note in state.english
    )
    return Plan(
        _changes(state, final_sources, final_english),
        additions,
        final_sources,
        final_english,
        analysis,
        sum(source_id not in skipped for source_id in linked),
        len(orphans),
        sorted(issues.values(), key=lambda issue: (issue.note_id, issue.code)),
        len(skipped),
        {source_id: note.note_id for source_id, note in linked.items()},
        renumber,
    )


def run_indonesian_sync(
    client: AnkiClient,
    *,
    source_deck: str = SOURCE_DECK,
    target_deck: str = TARGET_DECK,
    backup_dir: Path = Path("data/shared/backups"),
    dry_run: bool = False,
) -> IndonesianSyncResult:
    """Deduplicate, number, and reconcile English inverses from exact-parent notes."""
    if not source_deck.strip() or not target_deck.strip():
        raise ValueError("Source and English deck names must not be blank")
    source, target = source_deck.casefold(), target_deck.casefold()
    if source == target or source.startswith(target + "::"):
        raise ValueError("The English deck must not equal or contain the source deck")
    identity = json.dumps([client.url.rstrip("/"), source], ensure_ascii=False)
    digest = hashlib.sha256(identity.encode()).hexdigest()
    lock = Path(tempfile.gettempdir()) / f"anki-insights-{os.getuid()}" / digest
    with path_lock(lock):
        return _run(client, source_deck, target_deck, backup_dir, dry_run)


def _same_sequence(left: str, right: str) -> bool:
    return left == right or bool(
        _sequence_key(left) and _sequence_key(left) == _sequence_key(right)
    )


def _sequence_state(state: State, moves: list[SequenceMove]) -> State:
    wanted = {move.note_id: move.after for move in moves}
    return replace(
        state,
        sources=tuple(
            replace(note, sequence=wanted.get(note.note_id, note.sequence))
            for note in state.sources
        ),
        english=tuple(
            replace(note, sequence=wanted.get(note.note_id, note.sequence))
            for note in state.english
        ),
    )


def _save_pending(path: Path, moves: list[SequenceMove]) -> None:
    if moves:
        _write_json(path, {"version": 1, "moves": [asdict(move) for move in moves]})
    else:
        path.unlink(missing_ok=True)


def _read_pending(path: Path) -> list[SequenceMove]:
    if not path.exists():
        return []
    try:
        value = json.loads(path.read_text())
        if value["version"] != 1 or not isinstance(value["moves"], list):
            raise ValueError
        moves = [SequenceMove(**move) for move in value["moves"]]
        if any(
            type(move.note_id) is not int
            or type(move.source_id) is not int
            or not isinstance(move.before, str)
            or not isinstance(move.after, str)
            for move in moves
        ):
            raise ValueError
        return moves
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid Sequence recovery journal: {path}") from exc


def _pending_projection(
    state: State, moves: list[SequenceMove]
) -> tuple[list[SequenceMove], list[SequenceMove], list[Issue]]:
    notes = {note.note_id: note for note in (*state.sources, *state.english)}
    source_ids = {note.note_id for note in state.sources}
    groups: dict[int, list[SequenceMove]] = defaultdict(list)
    for move in moves:
        groups[move.source_id].append(move)
    safe = []
    unresolved = []
    issues: list[Issue] = []
    for source_id, group in groups.items():
        present = [move for move in group if move.note_id in notes]
        if any(
            not notes[move.note_id].writable
            or not (
                _same_sequence(notes[move.note_id].sequence, move.before)
                or _same_sequence(notes[move.note_id].sequence, move.after)
            )
            or ((move.note_id in source_ids) != (move.note_id == source_id))
            for move in present
        ):
            unresolved.extend(group)
            issues.extend(
                Issue(
                    move.note_id,
                    "sequence_conflict",
                    "An interrupted Sequence move conflicts with the current type, fields, deck, or value; review this pair.",
                )
                for move in present
            )
            continue
        for move in present:
            safe.append(
                replace(
                    move,
                    before=notes[move.note_id].sequence,
                    after=move.after if source_id in source_ids else "",
                )
            )
    return safe, unresolved, issues


def _apply_moves(
    client: AnkiClient,
    state: State,
    moves: list[SequenceMove],
    pending: Path,
    unresolved: list[SequenceMove],
    source: str,
    target: str,
) -> State:
    if _state(_fetch(client, source, target)) != state:
        raise ValueError(
            "Anki changed during planning; rerun sync-indonesian before writing"
        )
    _save_pending(pending, unresolved + moves)
    for move in moves:
        if move.before != move.after:
            client.update_note_fields(
                move.note_id, {state.fields["sequence"]: move.after}
            )
    expected = _sequence_state(state, moves)
    if _state(_fetch(client, source, target)) != expected:
        raise AnkiClientError(
            "Indonesian Sequence verification failed; rerun sync-indonesian"
        )
    _save_pending(pending, unresolved)
    return expected


def _staging_moves(state: State, plan: Plan) -> list[SequenceMove]:
    notes = {note.note_id: note for note in (*state.sources, *state.english)}
    occupied = {key for note in notes.values() if (key := _sequence_key(note.sequence))}
    rank = len(notes) + 1
    moves = []
    for source_id in plan.renumber:
        source = notes[source_id]
        target_id = plan.bindings.get(source_id)
        key = _sequence_key(source.sequence)
        if not key and target_id is not None:
            key = _sequence_key(notes[target_id].sequence)
        if not key:
            while str(rank) in occupied:
                rank += 1
            key = str(rank)
            occupied.add(key)
            rank += 1
        sequence = key.zfill(6)
        group = [SequenceMove(source_id, source_id, source.sequence, sequence)]
        if target_id is not None:
            group.append(
                SequenceMove(target_id, source_id, notes[target_id].sequence, sequence)
            )
        if any(move.before != move.after for move in group):
            moves.extend(group)
    return moves


def _apply_changes(client: AnkiClient, changes: list[Change]) -> None:
    additions: dict[str, list[int]] = defaultdict(list)
    removals: dict[str, list[int]] = defaultdict(list)
    for change in changes:
        if change.fields:
            client.update_note_fields(change.note_id, change.fields)
        if change.add_tags:
            additions[" ".join(change.add_tags)].append(change.note_id)
        if change.remove_tags:
            removals[" ".join(change.remove_tags)].append(change.note_id)
    for tags, ids in additions.items():
        client.add_tags(ids, tags)
    for tags, ids in removals.items():
        client.remove_tags(ids, tags)


def _run(
    client: AnkiClient, source: str, target: str, backup_dir: Path, dry_run: bool
) -> IndonesianSyncResult:
    raw = _fetch(client, source, target)
    run_dir = backup_dir / (
        "indonesian_sync_"
        + datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        + "_"
        + uuid4().hex[:8]
    )
    _write_json(run_dir / "before.json", raw)
    identity = json.dumps([client.url.rstrip("/"), source, target], ensure_ascii=False)
    pending = backup_dir / (
        ".indonesian_sequence_"
        + hashlib.sha256(identity.encode()).hexdigest()
        + ".json"
    )
    created: list[int] = []
    try:
        original = _state(raw)
        recovery, unresolved, recovery_issues = _pending_projection(
            original, _read_pending(pending)
        )
        state = _sequence_state(original, recovery)
        plan = _build_plan(state, target, recovery_issues)
        net_changes = _changes(original, plan.sources, plan.english)
        export_csv(plan.analysis.rows, str(run_dir / "dedup.csv"))
        with atomic_text(run_dir / "issues.csv") as handle:
            writer = csv.writer(handle)
            writer.writerow(["note_id", "issue_code", "issue_tag", "message"])
            writer.writerows(
                (issue.note_id, issue.code, ISSUE_PREFIX + issue.code, issue.message)
                for issue in plan.issues
            )
        _write_json(
            run_dir / "plan.json",
            {
                "source_deck": source,
                "english_deck": target,
                "model": MODEL,
                "matching_key": "Sequence",
                "fields": state.fields,
                "dry_run": dry_run,
                "create_deck": bool(plan.additions and not state.target_exists),
                "sources": len(state.sources),
                "matched": plan.matched,
                "vocabulary_duplicates": len(plan.analysis.duplicate_ids),
                "orphans": plan.orphans,
                "skipped_sources": plan.skipped,
                "issues": [
                    {**asdict(issue), "tag": ISSUE_PREFIX + issue.code}
                    for issue in plan.issues
                ],
                "updates": [asdict(change) for change in net_changes],
                "additions": plan.additions,
                "sequence_recovery": [asdict(move) for move in recovery],
            },
        )
        result = IndonesianSyncResult(
            len(state.sources),
            plan.matched,
            len(plan.additions),
            len(net_changes),
            len(plan.analysis.duplicate_ids),
            plan.orphans,
            dry_run,
            run_dir,
            len(plan.issues),
            len({issue.note_id for issue in plan.issues}),
            plan.skipped,
        )
        if dry_run:
            return result
        if recovery:
            state = _apply_moves(
                client, original, recovery, pending, unresolved, source, target
            )
        elif _state(_fetch(client, source, target)) != original:
            raise ValueError(
                "Anki changed during planning; rerun sync-indonesian before writing"
            )
        if plan.additions and not state.target_exists:
            client.create_deck(target)
            children = set(state.children)
            if target.startswith(source + "::"):
                children.add(
                    source + "::" + target[len(source) + 2 :].split("::", 1)[0]
                )
            state = replace(state, children=tuple(sorted(children)), target_exists=True)
            if _state(_fetch(client, source, target)) != state:
                raise ValueError(
                    "Anki changed during deck creation; rerun sync-indonesian"
                )

        # Establish shared working keys before editing adopted fields or creating
        # notes. These keys remain usable after a creation timeout. The local
        # journal only exists during a move and never supplies the normal key.
        staging = _staging_moves(state, plan)
        if staging:
            state = _apply_moves(
                client, state, staging, pending, unresolved, source, target
            )
        working = {note.note_id: note.sequence for note in state.sources}
        owners = {
            target_id: source_id for source_id, target_id in plan.bindings.items()
        }
        content_sources = tuple(
            replace(note, sequence=working[note.note_id]) for note in plan.sources
        )
        content_english = tuple(
            replace(note, sequence=working[owners[note.note_id]])
            if note.note_id in owners and owners[note.note_id] in plan.renumber
            else note
            for note in plan.english
        )
        _apply_changes(client, _changes(state, content_sources, content_english))
        final_to_source = {
            sequence: source_id for source_id, sequence in plan.renumber.items()
        }
        additions = []
        for addition in plan.additions:
            source_id = final_to_source[addition["fields"][state.fields["sequence"]]]
            additions.append(
                {
                    **addition,
                    "fields": {
                        **addition["fields"],
                        state.fields["sequence"]: working[source_id],
                    },
                }
            )
        for batch in batches(additions, client.batch_size):
            ids = client.add_notes(batch)
            created.extend(note_id for note_id in ids if note_id is not None)
            _write_json(run_dir / "created.json", created)
            if len(ids) != len(batch) or any(note_id is None for note_id in ids):
                raise AnkiClientError(
                    "Anki refused an English inverse; rerun sync-indonesian"
                )
        new_notes = []
        for note_id, addition in zip(created, additions, strict=True):
            fields = addition["fields"]
            new_notes.append(
                Note(
                    note_id,
                    fields[state.fields["front"]],
                    fields[state.fields["back"]],
                    fields[state.fields["sequence"]],
                    tuple(sorted(addition["tags"])),
                )
            )
        expected = replace(
            state,
            sources=content_sources,
            english=tuple(
                sorted((*content_english, *new_notes), key=lambda note: note.note_id)
            ),
        )
        if _state(_fetch(client, source, target)) != expected:
            raise AnkiClientError(
                "Indonesian sync verification failed; rerun sync-indonesian"
            )

        # Renumber the already matched pairs together. A retry completes a
        # partially applied move before it performs any new Sequence matching.
        new_targets = {
            final_to_source[addition["fields"][state.fields["sequence"]]]: note_id
            for note_id, addition in zip(created, plan.additions, strict=True)
        }
        bindings = {**plan.bindings, **new_targets}
        notes = {note.note_id: note for note in (*expected.sources, *expected.english)}
        final_moves = []
        for source_id, sequence in plan.renumber.items():
            group = [
                SequenceMove(source_id, source_id, notes[source_id].sequence, sequence)
            ]
            target_id = bindings.get(source_id)
            if target_id is not None:
                group.append(
                    SequenceMove(
                        target_id, source_id, notes[target_id].sequence, sequence
                    )
                )
            if any(move.before != move.after for move in group):
                final_moves.extend(group)
        if final_moves:
            expected = _apply_moves(
                client, expected, final_moves, pending, unresolved, source, target
            )
        after_raw = _fetch(client, source, target)
        if _state(after_raw) != expected:
            raise AnkiClientError(
                "Indonesian sync verification failed; rerun sync-indonesian"
            )
        _write_json(run_dir / "after.json", after_raw)
        _write_json(
            run_dir / "summary.json", {**asdict(result), "run_dir": str(run_dir)}
        )
    except (AnkiClientError, OSError, ValueError) as exc:
        _write_json(run_dir / "error.json", {"error": str(exc), "created_ids": created})
        raise
    return result
