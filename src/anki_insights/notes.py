"""Note data and field access, independent of AnkiConnect and NLP libraries."""

from typing import TypedDict


class AnkiField(TypedDict):
    value: str


class AnkiNote(TypedDict):
    noteId: int
    fields: dict[str, AnkiField]


def field_value(note: AnkiNote, name: str = "Front") -> str:
    """Read optional fields for operations that intentionally tolerate blanks."""
    fields = note.get("fields")
    if not isinstance(fields, dict):
        return ""
    field = fields.get(name)
    return str(field.get("value", "")) if isinstance(field, dict) else ""


def required_field_value(note: AnkiNote, name: str = "Front") -> str:
    """Reject incomplete Anki data before vocabulary reports or tags are written."""
    fields = note.get("fields")
    if not isinstance(fields, dict) or name not in fields:
        raise ValueError(
            f"Note {note['noteId']} has no field {name!r}; select --field "
            "with the target-language text."
        )
    field = fields[name]
    if not isinstance(field, dict) or not isinstance(field.get("value"), str):
        raise ValueError(f"Note {note['noteId']} has an invalid text field {name!r}")
    return field["value"]
