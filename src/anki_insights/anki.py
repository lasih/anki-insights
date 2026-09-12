from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import islice
from typing import Any, TypedDict, TypeVar

import requests

T = TypeVar("T")


def batches(items: Iterable[T], size: int) -> Iterator[list[T]]:
    """Consume an iterable in bounded, ordered batches."""
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValueError("batch size must be a positive integer")
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


class AnkiField(TypedDict):
    value: str


class AnkiNote(TypedDict):
    noteId: int
    fields: dict[str, AnkiField]


def deck_query(deck: str) -> str:
    """Quote deck names, including embedded quotes and backslashes."""
    escaped = deck.replace("\\", "\\\\").replace('"', '\\"')
    return f'deck:"{escaped}"'


class AnkiClientError(RuntimeError):
    pass


class AnkiClient:
    def __init__(
        self,
        url: str = "http://localhost:8765",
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
            raise AnkiClientError("AnkiConnect request failed") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise AnkiClientError("AnkiConnect returned invalid JSON") from exc
        if not isinstance(data, dict) or "result" not in data or "error" not in data:
            raise AnkiClientError("Invalid AnkiConnect response")
        if data.get("error"):
            raise AnkiClientError(data["error"])

        return data["result"]

    def find_notes(self, query: str) -> list[int]:
        return self._invoke("findNotes", query=query)

    def get_notes(self, note_ids: list[int]) -> list[AnkiNote]:
        return self._note_batches("notesInfo", note_ids)

    def iter_notes(self, note_ids: Iterable[int]) -> Iterator[AnkiNote]:
        """Fetch notes lazily, holding one response batch at a time."""
        for batch in batches(note_ids, self.batch_size):
            yield from self.get_notes(batch)

    def add_notes(self, notes: list[dict[str, Any]]) -> list[int | None]:
        return self._note_batches("addNotes", notes)

    def _note_batches(self, action: str, notes: list[Any]) -> list[Any]:
        result: list[Any] = []
        for batch in batches(notes, self.batch_size):
            response = self._invoke(action, notes=batch)
            if not isinstance(response, list) or len(response) != len(batch):
                raise AnkiClientError(
                    f"{action} returned an unexpected number of results"
                )
            result.extend(response)
        return result

    def add_tags(self, note_ids: list[int], tag: str) -> None:
        for batch in batches(note_ids, self.batch_size):
            self._invoke("addTags", notes=batch, tags=tag)

    def create_deck(self, deck_name: str) -> None:
        self._invoke("createDeck", deck=deck_name)
