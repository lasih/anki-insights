from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from anki_insights.anki import AnkiBatchError, AnkiClient
from anki_insights.core.collection import iter_notes, validated_notes
from anki_insights.core.models import AnkiNote
from anki_insights.core.ports import InvertGateway
from anki_insights.utils import (
    atomic_text,
    batches,
    now_ts,
    save_json,
    search_term,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InvertConfig:
    """Configuration for an inversion run."""

    anki_url: str
    source_deck: str
    target_deck: str
    source_tag: str = "copied_source"
    target_tag: str = "copied_inverted"
    model_name: str = "Basic"
    front_field: str = "Front"
    back_field: str = "Back"
    backup_root: str = "backup"
    dry_run: bool = False
    batch_size: int = 500

    def __post_init__(self) -> None:
        if self.source_deck == self.target_deck:
            raise ValueError("Source and target decks must differ")
        if self.front_field == self.back_field:
            raise ValueError("Front and back fields must differ")
        if self.batch_size < 1:
            raise ValueError("batch_size must be positive")


class Inverter:
    """Create inverted copies of notes from one deck into another."""

    def __init__(
        self, config: InvertConfig, *, client: InvertGateway | None = None
    ) -> None:
        self.config = config
        self.client = client

    def _find_source_notes(self, client: InvertGateway) -> list[int]:
        query = (
            search_term("deck", self.config.source_deck)
            + " -"
            + search_term("tag", self.config.source_tag)
        )
        return client.find_notes(query)

    def _normalize_field(self, fields: dict[str, Any], field_name: str) -> str:
        field = fields.get(field_name)
        if isinstance(field, dict):
            return str(field.get("value", "")).strip()
        return ""

    def _build_notes(
        self, notes: list[AnkiNote]
    ) -> tuple[list[dict[str, Any]], list[int]]:
        payload: list[dict[str, Any]] = []
        source_ids: list[int] = []

        for note in notes:
            note_id = note["noteId"]
            fields = note.get("fields", {})
            if not isinstance(fields, dict):
                continue
            front = self._normalize_field(fields, self.config.front_field)
            back = self._normalize_field(fields, self.config.back_field)

            if not front or not back:
                continue

            payload.append(
                {
                    "deckName": self.config.target_deck,
                    "modelName": self.config.model_name,
                    "fields": {
                        self.config.front_field: back,
                        self.config.back_field: front,
                    },
                    "tags": [self.config.target_tag],
                    "options": {"allowDuplicate": True},
                }
            )
            source_ids.append(note_id)

        return payload, source_ids

    def _tag_notes(
        self,
        client: InvertGateway,
        source_ids: list[int],
        created_ids: list[int | None],
    ) -> None:
        pairs = [
            (source, target)
            for source, target in zip(source_ids, created_ids, strict=True)
            if target is not None
        ]
        if pairs:
            client.add_tags([source for source, _ in pairs], self.config.source_tag)
            client.add_tags([target for _, target in pairs], self.config.target_tag)

    def run(self) -> dict[str, int | str]:
        """Run once with an owned client, or reuse a caller-owned injected client."""
        if self.client is not None:
            return self._run(self.client)
        with AnkiClient(self.config.anki_url) as client:
            return self._run(client)

    def _run(self, client: InvertGateway) -> dict[str, int | str]:
        source_ids = self._find_source_notes(client)
        if not source_ids:
            return {"found": 0, "created": 0, "backup": ""}
        notes = validated_notes(client.iter_notes(source_ids), check_unique=False)
        if self.config.dry_run:
            found = planned = 0
            for batch in batches(notes, self.config.batch_size):
                found += len(batch)
                planned += len(self._build_notes(batch)[0])
            return {"found": found, "created": 0, "planned": planned, "backup": ""}

        backup_dir = Path(self.config.backup_root) / now_ts()
        snapshot = backup_dir / "snapshot.jsonl"
        found = planned = 0
        # Complete validation and a durable snapshot before the first write.
        with atomic_text(snapshot) as handle:
            for batch in batches(notes, self.config.batch_size):
                found += len(batch)
                planned += len(self._build_notes(batch)[0])
                for note in batch:
                    handle.write(json.dumps(note, ensure_ascii=False) + "\n")
        summary: dict[str, int | str] = {
            "found": found,
            "created": 0,
            "backup": str(backup_dir),
        }
        save_json(backup_dir / "run_summary.json", {**summary, "state": "prepared"})
        if not planned:
            return summary
        client.create_deck(self.config.target_deck)
        self._create_from_snapshot(client, snapshot, backup_dir, summary)
        save_json(backup_dir / "run_summary.json", {**summary, "state": "complete"})
        return summary

    def _create_from_snapshot(
        self,
        client: InvertGateway,
        snapshot: Path,
        backup_dir: Path,
        summary: dict[str, int | str],
    ) -> None:
        source_ids: list[int] = []
        created_ids: list[int | None] = []
        for index, batch in enumerate(
            batches(iter_notes(snapshot), self.config.batch_size), 1
        ):
            payload, valid_ids = self._build_notes(batch)
            if not payload:
                continue
            # Intent is persisted before sending; an unfinished journal marks
            # this batch as uncertain after interruption, never safe to replay.
            journal = backup_dir / "batches" / f"{index:06d}.json"
            save_json(journal, {"source_ids": valid_ids, "state": "pending"})
            try:
                targets = client.add_notes(payload)
            except AnkiBatchError as exc:
                save_json(
                    journal,
                    {
                        "source_ids": valid_ids,
                        "created_ids": list(exc.completed),
                        "state": "partial",
                        "failed_batch": exc.failed_batch,
                    },
                )
                save_json(
                    backup_dir / "created_notes.json",
                    {
                        "source_ids": source_ids + valid_ids,
                        "created_ids": created_ids + list(exc.completed),
                        "complete": False,
                    },
                )
                raise
            save_json(
                journal,
                {"source_ids": valid_ids, "created_ids": targets, "state": "created"},
            )
            source_ids.extend(valid_ids)
            created_ids.extend(targets)
            self._tag_notes(client, valid_ids, targets)
            save_json(
                journal,
                {"source_ids": valid_ids, "created_ids": targets, "state": "tagged"},
            )
        summary["created"] = sum(target is not None for target in created_ids)
        save_json(
            backup_dir / "created_notes.json",
            {"source_ids": source_ids, "created_ids": created_ids},
        )


__all__ = ["InvertConfig", "Inverter"]
