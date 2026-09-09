"""Minimal structural boundaries for injectable collection adapters."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, Protocol


class NoteReader(Protocol):
    def find_notes(self, query: str) -> list[int]: ...
    def iter_notes(self, note_ids: Iterable[int]) -> Iterator[dict[str, Any]]: ...


class DedupGateway(NoteReader, Protocol):
    def add_tags(self, note_ids: Iterable[int], tag: str) -> None: ...


class InvertGateway(DedupGateway, Protocol):
    def add_notes(self, notes: Iterable[dict[str, Any]]) -> list[int | None]: ...
    def create_deck(self, deck_name: str) -> None: ...
