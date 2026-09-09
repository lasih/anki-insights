"""Shared note shapes and field access; independent of I/O and analysis."""

from __future__ import annotations

from typing import TypedDict


class AnkiField(TypedDict):
    """A field as returned by AnkiConnect, with optional extra metadata."""

    value: str


class AnkiNote(TypedDict, total=False):
    """A note as returned by AnkiConnect. Validation occurs at input boundaries."""

    noteId: int
    fields: dict[str, AnkiField]


def field_value(note: AnkiNote, name: str) -> str:
    """Read a field tolerantly, preserving the legacy deduplication coercions."""
    fields = note.get("fields")
    if not isinstance(fields, dict):
        return ""
    value = fields.get(name)
    return str(value.get("value", "")) if isinstance(value, dict) else ""
