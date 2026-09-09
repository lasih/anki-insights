"""Validated offline readers and portable note snapshots."""

from __future__ import annotations

import csv
import json
from collections.abc import Generator, Iterable, Iterator
from pathlib import Path
from typing import Any, cast

from anki_insights.core.models import AnkiNote
from anki_insights.utils import now_ts, save_json


def validate_note(note: Any) -> AnkiNote:
    """Validate one boundary record, preserving extra Anki metadata."""
    if not isinstance(note, dict):
        raise ValueError("Each note must be an object")
    note_id = note.get("noteId")
    if type(note_id) is not int:
        raise ValueError("Each note needs a unique integer noteId")
    fields = note.get("fields")
    if not isinstance(fields, dict) or not fields:
        raise ValueError(f"Note {note_id} needs a nonempty fields object")
    for name, value in fields.items():
        if (
            not isinstance(name, str)
            or not name
            or not isinstance(value, dict)
            or not isinstance(value.get("value"), str)
        ):
            raise ValueError(
                f"Note {note_id}, field {name}: expected {{'value': text}}"
            )
    return cast(AnkiNote, note)


def validated_notes(
    notes: Iterable[Any],
    *,
    required_fields: tuple[str, ...] = (),
    check_unique: bool = True,
) -> Iterator[AnkiNote]:
    """Validate as consumed. Uniqueness checking retains IDs, never full notes."""
    seen: set[int] = set()
    for raw in notes:
        note = validate_note(raw)
        note_id = note["noteId"]
        if check_unique:
            if note_id in seen:
                raise ValueError(f"Note {note_id} needs a unique integer noteId")
            seen.add(note_id)
        require_fields((note,), *required_fields)
        yield note


def validate_notes(data: Any) -> list[AnkiNote]:
    if not isinstance(data, list):
        raise ValueError("Notes must be a JSON array")
    # Preserve the historical return-by-reference contract.
    for _ in validated_notes(data):
        pass
    return cast(list[AnkiNote], data)


def require_fields(notes: Iterable[AnkiNote], *names: str) -> None:
    """Reject field typos before a run can classify all notes as empty."""
    for note in notes:
        missing = [name for name in names if name not in note["fields"]]
        if missing:
            raise ValueError(
                f"Missing required fields {', '.join(missing)} in note {note['noteId']}"
            )


def _read_json(path: Path) -> list[AnkiNote]:
    with path.open(encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if isinstance(data, dict) and data.get("schema_version") == 1:
        data = data.get("notes")
    return validate_notes(data)


def _read_delimited(path: Path) -> Iterator[AnkiNote]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(
            handle, delimiter="\t" if path.suffix.lower() == ".tsv" else ","
        )
        header = reader.fieldnames
        if (
            not header
            or any(not name for name in header)
            or len(set(header)) != len(header)
        ):
            raise ValueError("CSV/TSV requires unique field names in its header")
        for index, row in enumerate(reader, 1):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CSV/TSV row {index}: column count must match header")
            yield {
                "noteId": index,
                "fields": {name: {"value": value} for name, value in row.items()},
            }


def iter_notes(
    path: str | Path, front_field: str = "Front"
) -> Generator[AnkiNote, None, None]:
    """Read TXT/CSV/TSV/JSONL incrementally; JSON arrays are materialized.

    CSV/TXT IDs are synthetic and unique without tracking prior records. JSONL
    IDs are supplied by the caller and checked for uniqueness using an ID set.
    Close the iterator if abandoning it before exhaustion to release its file.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".json":
        yield from _read_json(path)
    elif suffix in {".csv", ".tsv"}:
        yield from _read_delimited(path)
    elif suffix == ".txt":
        if not front_field:
            raise ValueError("front_field must not be empty")
        with path.open(encoding="utf-8-sig") as handle:
            for index, line in enumerate(handle, 1):
                yield {
                    "noteId": index,
                    "fields": {front_field: {"value": line.rstrip("\r\n")}},
                }
    elif suffix == ".jsonl":
        with path.open(encoding="utf-8-sig") as handle:
            yield from validated_notes(
                json.loads(line) for line in handle if line.strip()
            )
    else:
        raise ValueError("Supported input formats: .json, .jsonl, .csv, .tsv, .txt")


def load_notes(path: str | Path, front_field: str = "Front") -> list[AnkiNote]:
    """Collect ``iter_notes`` for APIs needing random access."""
    return list(iter_notes(path, front_field))


def snapshot_notes(notes: list[AnkiNote], root: str, operation: str) -> str:
    """Save note content before mutations; this is not a collection/media backup."""
    path = Path(root) / f"{operation}_{now_ts()}" / "snapshot.json"
    save_json(path, {"schema_version": 1, "operation": operation, "notes": notes})
    return str(path)
