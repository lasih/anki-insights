from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

import requests

from .iterables import batches as batches
from .notes import AnkiField as AnkiField
from .notes import AnkiNote as AnkiNote
from .paths import ANKI_URL


def _quoted_query(kind: str, value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("*", r"\*")
        .replace("_", r"\_")
    )
    return f'{kind}:"{escaped}"'


def deck_query(deck: str) -> str:
    """Match a literal deck name and its subdecks, including wildcard characters."""
    return _quoted_query("deck", deck)


def tag_query(tag: str) -> str:
    return _quoted_query("tag", tag)


class AnkiClientError(RuntimeError):
    pass


class AnkiClient:
    def __init__(
        self,
        url: str = ANKI_URL,
        timeout: int = 60,
        batch_size: int = 500,
    ) -> None:
        if (
            isinstance(batch_size, bool)
            or not isinstance(batch_size, int)
            or batch_size < 1
        ):
            raise ValueError("batch_size must be a positive integer")
        self.url = url
        self.timeout = timeout
        self.batch_size = batch_size

    def _invoke(self, action: str, **params: Any) -> Any:
        try:
            response = requests.post(
                self.url,
                json={"action": action, "version": 6, "params": params},
                timeout=self.timeout,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            raise AnkiClientError(
                f"AnkiConnect request failed during {action} ({type(exc).__name__})"
            ) from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise AnkiClientError("AnkiConnect returned invalid JSON") from exc
        if not isinstance(data, dict) or "result" not in data or "error" not in data:
            raise AnkiClientError("Invalid AnkiConnect response")
        if data["error"] is not None:
            raise AnkiClientError(data["error"])

        return data["result"]

    def find_notes(self, query: str) -> list[int]:
        result = self._invoke("findNotes", query=query)
        if not isinstance(result, list) or any(
            type(note_id) is not int for note_id in result
        ):
            raise AnkiClientError("findNotes returned invalid note IDs")
        return result

    def get_notes(self, note_ids: list[int]) -> list[AnkiNote]:
        notes: list[AnkiNote] = []
        for batch, response in self._note_batches("notesInfo", note_ids):
            for note, note_id in zip(response, batch, strict=True):
                if (
                    not isinstance(note, dict)
                    or type(note.get("noteId")) is not int
                    or note["noteId"] != note_id
                ):
                    raise AnkiClientError(
                        "notesInfo returned missing or mismatched note IDs"
                    )
            notes.extend(response)
        return notes

    def iter_notes(self, note_ids: Iterable[int]) -> Iterator[AnkiNote]:
        """Fetch notes lazily, holding one response batch at a time."""
        for batch in batches(note_ids, self.batch_size):
            yield from self.get_notes(batch)

    def add_notes(self, notes: list[dict[str, Any]]) -> list[int | None]:
        result: list[int | None] = []
        for _, response in self._note_batches("addNotes", notes):
            if any(
                note_id is not None and type(note_id) is not int for note_id in response
            ):
                raise AnkiClientError("addNotes returned invalid note IDs")
            result.extend(response)
        return result

    def _note_batches(
        self, action: str, notes: list[Any]
    ) -> Iterator[tuple[list[Any], list[Any]]]:
        for batch in batches(notes, self.batch_size):
            response = self._invoke(action, notes=batch)
            if not isinstance(response, list) or len(response) != len(batch):
                raise AnkiClientError(
                    f"{action} returned an unexpected number of results"
                )
            yield batch, response

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        self._update_tags("addTags", note_ids, tag)

    def remove_tags(self, note_ids: list[int], tags: str) -> None:
        self._update_tags("removeTags", note_ids, tags)

    def _update_tags(self, action: str, note_ids: list[int], tags: str) -> None:
        for batch in batches(note_ids, self.batch_size):
            self._invoke(action, notes=batch, tags=tags)

    def create_deck(self, deck_name: str) -> None:
        self._invoke("createDeck", deck=deck_name)

    def _names(self, action: str, **params: Any) -> list[str]:
        result = self._invoke(action, **params)
        if not isinstance(result, list) or any(
            not isinstance(name, str) or not name.strip() for name in result
        ):
            raise AnkiClientError(f"{action} returned invalid names")
        return result

    def deck_names(self) -> list[str]:
        return self._names("deckNames")

    def model_names(self) -> list[str]:
        return self._names("modelNames")

    def model_field_names(self, model: str) -> list[str]:
        return self._names("modelFieldNames", modelName=model)

    def add_model_field(self, model: str, field: str) -> None:
        """Append a field without changing existing field order or templates."""
        self._invoke("modelFieldAdd", modelName=model, fieldName=field)

    def update_note_fields(self, note_id: int, fields: dict[str, str]) -> None:
        self._invoke("updateNoteFields", note={"id": note_id, "fields": fields})
