"""Mandarin owns the three-way field and tag mapping; hanzi is the only key."""

from __future__ import annotations

import fcntl
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Any
from uuid import uuid4

from anki_insights.anki import AnkiClient, AnkiClientError
from anki_insights.deduplicate import export_csv
from anki_insights.pinyin import PinyinConverter
from anki_insights.storage import atomic_text
from anki_insights.tokenizers import Tokenizer

from .bronze import (
    EXPORT_DIR,
    FIELDS,
    ExportNote,
    discover_decks,
    fetch_live_notes,
    save_live_bronze,
    write_snapshot,
)
from .normalization import ISSUE_PREFIX, normalize_hanzi
from .preflight import (
    MODELS,
    NoteIssue,
    SyncBlocked,
    analyze_mandarin,
    describe_note,
    inspect_notes,
    project_dedup,
    project_diagnostics,
)


@dataclass(frozen=True)
class Update:
    note_id: int
    fields: dict[str, str]
    add_tags: list[str]
    remove_tags: list[str]


@dataclass(frozen=True)
class SyncPlan:
    updates: list[Update]
    additions: list[dict[str, Any]]
    expected: list[ExportNote]


@dataclass(frozen=True)
class SyncResult:
    updated: int
    created: int
    dry_run: bool
    run_dir: Path
    duplicates: int = 0


def model_fields(client: AnkiClient) -> dict[str, dict[str, str]]:
    result = {}
    for model in set(MODELS.values()):
        names = client.model_field_names(model)
        mapping = {name.casefold(): name for name in names}
        expected = FIELDS["mandarin" if model == "中文" else "english"]
        if len(mapping) != len(names) or set(mapping) - {"sequence"} != set(expected):
            raise ValueError(
                f"Note type {model!r}: expected {expected} and optional Sequence, got {names}"
            )
        result[model] = mapping
    return result


def build_plan(
    notes: list[ExportNote],
    decks: dict[str, str],
    fields: dict[str, dict[str, str]],
    converter: PinyinConverter,
) -> SyncPlan:
    """Validate the whole snapshot before proposing any mutations."""
    indexed: dict[str, dict[str, list[ExportNote]]] = defaultdict(
        lambda: defaultdict(list)
    )
    issues = inspect_notes(notes)
    pronunciations = {}
    for note in notes:
        if (
            note.language != "mandarin"
            or note.note_id is None
            or not normalize_hanzi(note.front, note.is_html)
        ):
            continue
        try:
            pinyin = escape(converter.convert(note.front), quote=False)
            if not pinyin:
                raise ValueError("conversion returned no pronunciation")
            pronunciations[note.note_id] = pinyin
        except ValueError as exc:
            issues.append(
                NoteIssue(
                    note.note_id,
                    "pinyin_error",
                    f"{describe_note(note)}: cannot generate Pinyin: {exc}",
                )
            )
    if any(issue.blocks_sync for issue in issues):
        raise SyncBlocked(issues)
    for note in notes:
        key = normalize_hanzi(note.hanzi, note.is_html)
        assert key is not None
        indexed[key][note.language].append(note)

    updates = []
    additions = []
    expected_by_id = {note.note_id: note for note in notes}
    # Anki note IDs encode creation time in milliseconds. Rank the Mandarin
    # anchors only; translation creation times and existing sequence values do not
    # participate in numbering or matching.
    parent_ids = sorted(
        note.note_id
        for note in notes
        if note.language == "mandarin" and note.note_id is not None
    )
    width = max(6, len(str(len(parent_ids))))
    sequences = {
        note_id: str(rank).zfill(width) for rank, note_id in enumerate(parent_ids, 1)
    }
    for languages in indexed.values():
        if "mandarin" not in languages:
            # A deleted parent must not leave an orphan claiming a reused number.
            for matches in languages.values():
                target = matches[0]
                if target.sequence:
                    assert target.note_id is not None
                    updates.append(
                        Update(
                            target.note_id,
                            {fields["Lang"].get("sequence", "Sequence"): ""},
                            [],
                            [],
                        )
                    )
                    expected_by_id[target.note_id] = replace(target, sequence="")
            continue  # The quality checker reports orphan translations.
        parent = languages["mandarin"][0]
        assert parent.note_id is not None and parent.english is not None
        pinyin = pronunciations[parent.note_id]
        sequence = sequences[parent.note_id]
        changed = {}
        if parent.pinyin != pinyin:
            changed[fields["中文"]["pinyin"]] = pinyin
        if parent.sequence != sequence:
            changed[fields["中文"].get("sequence", "Sequence")] = sequence
        if changed:
            updates.append(Update(parent.note_id, changed, [], []))
            expected_by_id[parent.note_id] = replace(
                parent, pinyin=pinyin, sequence=sequence
            )
        inherited = {
            tag for tag in parent.tags.split() if not tag.startswith(ISSUE_PREFIX)
        }
        for language in ("indonesian", "english"):
            desired = {
                "front": parent.back if language == "indonesian" else parent.english,
                "back": parent.english if language == "indonesian" else parent.back,
                "hanzi": parent.front,
                "sequence": sequence,
            }
            if language not in languages:
                additions.append(
                    {
                        "deckName": decks[language],
                        "modelName": "Lang",
                        "fields": {
                            fields["Lang"].get(name, "Sequence"): value
                            for name, value in desired.items()
                        },
                        "tags": sorted(inherited),
                        # Different hanzi can legitimately share a translated Front.
                        # Uniqueness was already checked using the hanzi anchor above.
                        "options": {"allowDuplicate": True},
                    }
                )
                continue
            target = languages[language][0]
            assert target.note_id is not None
            changed = {
                fields["Lang"].get(name, "Sequence"): value
                for name, value in desired.items()
                if getattr(target, name) != value
            }
            current = set(target.tags.split())
            wanted = inherited | {
                tag for tag in current if tag.startswith(ISSUE_PREFIX)
            }
            add, remove = sorted(wanted - current), sorted(current - wanted)
            if changed or add or remove:
                updates.append(Update(target.note_id, changed, add, remove))
                expected_by_id[target.note_id] = replace(
                    target,
                    front=desired["front"],
                    back=desired["back"],
                    hanzi=desired["hanzi"],
                    sequence=sequence,
                    tags=" ".join(sorted(wanted)),
                )
    return SyncPlan(updates, additions, list(expected_by_id.values()))


def _signature(notes: list[ExportNote]) -> set[ExportNote]:
    return {
        replace(note, tags=" ".join(sorted(set(note.tags.split())))) for note in notes
    }


def _write_json(path: Path, value: Any) -> None:
    with atomic_text(path) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _reconcile_tags(
    plan: SyncPlan, original: list[ExportNote], expected: list[ExportNote]
) -> SyncPlan:
    """Combine field actions and all planned tags against the untouched snapshot."""
    fields = {update.note_id: update.fields for update in plan.updates}
    by_id = {note.note_id: note for note in expected}
    updates = []
    for note in original:
        assert note.note_id is not None
        before = set(note.tags.split())
        after = set(by_id[note.note_id].tags.split())
        changed = fields.get(note.note_id, {})
        if changed or before != after:
            updates.append(
                Update(
                    note.note_id,
                    changed,
                    sorted(after - before),
                    sorted(before - after),
                )
            )
    return SyncPlan(updates, plan.additions, expected)


def run_sync(
    client: AnkiClient,
    database: Path,
    *,
    decks: dict[str, str | None] | None = None,
    bronze_dir: Path = EXPORT_DIR,
    backup_dir: Path = Path("data/shared/backups"),
    dry_run: bool = False,
    converter: PinyinConverter | None = None,
    tokenizer: Tokenizer | None = None,
) -> SyncResult:
    """Snapshot, plan, freshness check, apply, verify, then refresh bronze.

    The local lock prevents overlapping CLI runs against this warehouse. AnkiConnect
    has no transaction/CAS API: interrupted writes are reconciled on the next run.
    """
    database.parent.mkdir(parents=True, exist_ok=True)
    with (database.parent / "sync.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Another warehouse sync is running") from exc
        resolved = discover_decks(client, decks)
        notes = fetch_live_notes(client, resolved)
        save_live_bronze(notes, database, bronze_dir)
        run_dir = backup_dir / (
            "sync_"
            + datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
            + "_"
            + uuid4().hex[:8]
        )
        write_snapshot(notes, run_dir / "before.json")
        schema = model_fields(client)
        analysis = analyze_mandarin(notes, tokenizer)
        export_csv(analysis.rows, str(run_dir / "dedup.csv"))
        projected = project_dedup(notes, analysis)
        blocked = None
        try:
            plan = build_plan(
                projected, resolved, schema, converter or PinyinConverter()
            )
        except SyncBlocked as exc:
            blocked = exc
            plan = SyncPlan([], [], projected)
        diagnostics = blocked.issues if blocked else inspect_notes(plan.expected)
        expected = project_diagnostics(plan.expected, diagnostics)
        plan = _reconcile_tags(plan, notes, expected)
        missing_sequence = (
            [model for model, mapping in schema.items() if "sequence" not in mapping]
            if blocked is None
            else []
        )
        blocked_summary = ""
        if blocked:
            problem_ids = {
                issue.note_id for issue in blocked.issues if issue.blocks_sync
            }
            by_id = {note.note_id: note for note in notes}
            vocabulary = [
                f"{describe_note(by_id[row['note_id']])}: "
                + (
                    "vocabulary duplicate (token_duplicate); all words are already covered."
                    if row["status"] == "DUPLICATE"
                    else "no readable vocabulary."
                    if row["status"] == "EMPTY"
                    else "adds new vocabulary (not token_duplicate)."
                )
                for row in analysis.rows
                if row["note_id"] in problem_ids
            ]
            blocked_summary = "\n".join(
                [
                    *vocabulary,
                    "Dry run: issue/duplicate tags are planned; no Anki changes."
                    if dry_run
                    else "Issue and duplicate tags refreshed; field updates, note-type changes and note creation were skipped.",
                    "Fix the tagged notes and rerun anki-warehouse sync.",
                    f"Plan and vocabulary report: {run_dir.resolve()}",
                ]
            )
        _write_json(
            run_dir / "plan.json",
            {
                "decks": resolved,
                "models": MODELS,
                "fields": schema,
                "dry_run": dry_run,
                "add_sequence_field": missing_sequence,
                "blocked": [
                    asdict(issue) for issue in diagnostics if issue.blocks_sync
                ],
                "vocabulary_duplicates": len(analysis.duplicate_ids),
                "updates": [asdict(update) for update in plan.updates],
                "additions": plan.additions,
            },
        )
        if dry_run:
            if blocked:
                raise SyncBlocked(blocked.issues, blocked_summary)
            return SyncResult(
                len(plan.updates),
                len(plan.additions),
                True,
                run_dir,
                len(analysis.duplicate_ids),
            )
        if (
            discover_decks(client, decks) != resolved
            or model_fields(client) != schema
            or _signature(fetch_live_notes(client, resolved)) != _signature(notes)
        ):
            raise ValueError("Anki changed during planning; rerun sync before writing")
        created: list[int] = []
        try:
            for model in missing_sequence:
                client.add_model_field(model, "Sequence")
            expected_schema = (
                schema
                if blocked
                else {
                    model: {**mapping, "sequence": mapping.get("sequence", "Sequence")}
                    for model, mapping in schema.items()
                }
            )
            if model_fields(client) != expected_schema or _signature(
                fetch_live_notes(client, resolved)
            ) != _signature(notes):
                raise AnkiClientError(
                    "Anki changed or Sequence field creation failed; rerun sync"
                )
            schema = expected_schema
            for update in plan.updates:
                if update.fields:
                    client.update_note_fields(update.note_id, update.fields)
                if update.add_tags:
                    client.add_tags([update.note_id], " ".join(update.add_tags))
                if update.remove_tags:
                    client.remove_tags([update.note_id], " ".join(update.remove_tags))
            # Persist each acknowledged ID; never retry a timed-out write blindly.
            for addition in plan.additions:
                ids = client.add_notes([addition])
                if len(ids) != 1 or ids[0] is None:
                    raise AnkiClientError(
                        "Anki refused to create a translation; rerun sync"
                    )
                created.append(ids[0])
                _write_json(run_dir / "created.json", created)
            after = fetch_live_notes(client, resolved)
            existing = [note for note in after if note.note_id not in created]
            if _signature(existing) != _signature(plan.expected):
                raise AnkiClientError("Anki field/tag verification failed; rerun sync")
            new_by_id = {
                note.note_id: note for note in after if note.note_id in created
            }
            for note_id, addition in zip(created, plan.additions, strict=True):
                note = new_by_id.get(note_id)
                if (
                    note is None
                    or note.note_type != "Lang"
                    or note.deck_name != addition["deckName"]
                    or set(note.tags.split()) != set(addition["tags"])
                    or any(
                        getattr(note, key) != addition["fields"][schema["Lang"][key]]
                        for key in (*FIELDS["english"], "sequence")
                    )
                ):
                    raise AnkiClientError(
                        "Anki translation creation verification failed; rerun sync"
                    )
            save_live_bronze(after, database, bronze_dir)
            write_snapshot(after, run_dir / "after.json")
        except (AnkiClientError, OSError, ValueError) as exc:
            _write_json(
                run_dir / "error.json", {"error": str(exc), "created_ids": created}
            )
            raise
        if blocked:
            raise SyncBlocked(blocked.issues, blocked_summary)
        return SyncResult(
            len(plan.updates), len(created), False, run_dir, len(analysis.duplicate_ids)
        )
