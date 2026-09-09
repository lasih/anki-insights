"""Validated offline input and portable note snapshots."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, cast

from .deduplicate import AnkiNote
from .utils import now_ts, save_json


def validate_notes(data: Any) -> list[AnkiNote]:
    if not isinstance(data, list):
        raise ValueError("Notes must be a JSON array")
    seen: set[int] = set()
    for index, note in enumerate(data, 1):
        if not isinstance(note, dict):
            raise ValueError(f"Note {index} must be an object")
        note_id = note.get("noteId")
        if type(note_id) is not int or note_id in seen:
            raise ValueError(f"Note {index} needs a unique integer noteId")
        seen.add(note_id)
        fields = note.get("fields")
        if not isinstance(fields, dict) or not fields:
            raise ValueError(f"Note {note_id} needs a nonempty fields object")
        for name, value in fields.items():
            if not isinstance(value, dict) or not isinstance(value.get("value"), str):
                raise ValueError(
                    f"Note {note_id}, field {name}: expected {{'value': text}}"
                )
    return cast(list[AnkiNote], data)


def require_fields(notes: list[AnkiNote], *names: str) -> None:
    """Reject field typos before a run can classify all notes as empty."""
    missing = [n["noteId"] for n in notes if any(k not in n["fields"] for k in names)]
    if missing:
        raise ValueError(
            f"Missing required fields {', '.join(names)} in notes {missing[:10]}"
        )


def load_notes(path: str | Path, front_field: str = "Front") -> list[AnkiNote]:
    """Read Anki JSON/snapshots, headered CSV/TSV, or one front per TXT line."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and data.get("schema_version") == 1:
            data = data.get("notes")
        return validate_notes(data)
    if suffix == ".txt":
        rows = [
            {front_field: line}
            for line in path.read_text(encoding="utf-8-sig").splitlines()
        ]
    elif suffix in {".csv", ".tsv"}:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t" if suffix == ".tsv" else ",")
            if not reader.fieldnames or len(set(reader.fieldnames)) != len(
                reader.fieldnames
            ):
                raise ValueError("CSV/TSV requires unique field names in its header")
            rows = list(reader)
            if any(None in row or any(v is None for v in row.values()) for row in rows):
                raise ValueError("CSV/TSV rows must match the header column count")
    else:
        raise ValueError("Supported input formats: .json, .csv, .tsv, .txt")
    return validate_notes(
        [
            {
                "noteId": index,
                "fields": {key: {"value": value} for key, value in row.items()},
            }
            for index, row in enumerate(rows, 1)
        ]
    )


def snapshot_notes(notes: list[AnkiNote], root: str, operation: str) -> str:
    """Save note content before mutations; this is not a collection/media backup."""
    path = Path(root) / f"{operation}_{now_ts()}" / "snapshot.json"
    save_json(str(path), {"schema_version": 1, "operation": operation, "notes": notes})
    return str(path)
