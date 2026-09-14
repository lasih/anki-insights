from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .anki import AnkiClient, deck_query
from .iterables import batches
from .notes import AnkiNote, field_value
from .paths import BACKUPS_DIR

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
    backup_root: str = str(BACKUPS_DIR)

    def __post_init__(self) -> None:
        if not self.front_field.strip() or not self.back_field.strip():
            raise ValueError("Front and back field names must not be empty")
        if self.front_field == self.back_field:
            raise ValueError("Front and back fields must be different")
        for tag in (self.source_tag, self.target_tag):
            if not tag or any(char.isspace() for char in tag):
                raise ValueError("Each inversion tag must be one non-empty tag")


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
        with (backup_dir / "snapshot.json").open("w", encoding="utf-8") as snapshot:
            json.dump(source_notes, snapshot, ensure_ascii=False, indent=2)

        created = 0
        deck_created = False
        with (backup_dir / "created.jsonl").open("w", encoding="utf-8") as journal:
            for batch in batches(source_notes, self.client.batch_size):
                payload, valid_ids = self._build_notes(batch)
                if not payload:
                    continue
                if not deck_created:
                    self.client.create_deck(self.config.target_deck)
                    deck_created = True
                created_ids = self.client.add_notes(payload)
                for source, target in zip(valid_ids, created_ids, strict=True):
                    if target is not None:
                        journal.write(
                            json.dumps({"source": source, "target": target}) + "\n"
                        )
                        created += 1
                journal.flush()
                self._tag_notes(valid_ids, created_ids)

        summary: dict[str, int | str] = {
            "found": len(source_notes),
            "created": created,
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
