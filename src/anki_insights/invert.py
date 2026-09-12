from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .anki import AnkiClient, AnkiNote, deck_query
from .text import field_value

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InvertConfig:
    anki_url: str
    source_deck: str
    target_deck: str
    source_tag: str = "copied_source"
    target_tag: str = "copied_inverted"
    model_name: str = "Basic"
    front_field: str = "Front"
    back_field: str = "Back"
    backup_root: str = "backup"


class Inverter:
    def __init__(
        self, config: InvertConfig, *, client: AnkiClient | None = None
    ) -> None:
        self.config = config
        self.client = client if client is not None else AnkiClient(config.anki_url)

    def _find_source_notes(self) -> list[int]:
        query = f"{deck_query(self.config.source_deck)} -tag:{self.config.source_tag}"
        return self.client.find_notes(query)

    def _build_notes(
        self, notes: list[AnkiNote]
    ) -> tuple[list[dict[str, Any]], list[int]]:
        payload: list[dict[str, Any]] = []
        source_ids: list[int] = []

        for note in notes:
            note_id = note["noteId"]
            front = field_value(note, self.config.front_field).strip()
            back = field_value(note, self.config.back_field).strip()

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
                    "tags": [],
                    "options": {"allowDuplicate": True},
                }
            )
            source_ids.append(note_id)

        return payload, source_ids

    def _tag_notes(self, source_ids: list[int], created_ids: list[int | None]) -> None:
        pairs = [
            (source, target)
            for source, target in zip(source_ids, created_ids, strict=True)
            if target is not None
        ]
        if pairs:
            self.client.add_tags(
                [source for source, _ in pairs], self.config.source_tag
            )
            self.client.add_tags(
                [target for _, target in pairs], self.config.target_tag
            )

    def run(self) -> dict[str, int | str]:
        source_ids = self._find_source_notes()
        source_notes = self.client.get_notes(source_ids)
        backup_dir = Path(self.config.backup_root) / datetime.now().strftime(
            "%Y-%m-%d_%H-%M-%S_%f"
        )
        backup_dir.mkdir(parents=True, exist_ok=False)
        (backup_dir / "snapshot.json").write_text(
            json.dumps(source_notes, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        payload, valid_ids = self._build_notes(source_notes)
        created_ids: list[int | None] = []
        if payload:
            self.client.create_deck(self.config.target_deck)
            created_ids = self.client.add_notes(payload)
            self._tag_notes(valid_ids, created_ids)

        summary: dict[str, int | str] = {
            "found": len(source_notes),
            "created": sum(1 for item in created_ids if item is not None),
            "backup": str(backup_dir),
        }
        (backup_dir / "run_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info(
            "Found: %d Created: %d Backup: %s",
            summary["found"],
            summary["created"],
            backup_dir,
        )
        return summary
