from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from anki_insights.anki import AnkiClient
from anki_insights.utils import ensure_dir, now_ts, save_json, search_term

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

    def __post_init__(self) -> None:
        if self.source_deck == self.target_deck:
            raise ValueError("Source and target decks must differ")
        if self.front_field == self.back_field:
            raise ValueError("Front and back fields must differ")


class Inverter:
    """Create inverted copies of notes from one deck into another."""

    def __init__(self, config: InvertConfig) -> None:
        self.config = config
        self.client = AnkiClient(config.anki_url)

    def _find_source_notes(self) -> List[int]:
        query = (
            search_term("deck", self.config.source_deck)
            + " -"
            + search_term("tag", self.config.source_tag)
        )
        return self.client.find_notes(query)

    def _normalize_field(self, fields: Dict[str, Any], field_name: str) -> str:
        field = fields.get(field_name)
        if isinstance(field, dict):
            return str(field.get("value", "")).strip()
        return ""

    def _build_notes(
        self, notes: List[Dict[str, Any]]
    ) -> tuple[List[Dict[str, Any]], List[int]]:
        payload: List[Dict[str, Any]] = []
        source_ids: List[int] = []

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
        self, source_ids: List[int], created_ids: List[Optional[int]]
    ) -> None:
        for source_id, target_id in zip(source_ids, created_ids, strict=True):
            if target_id is None:
                continue
            self.client.add_tags([source_id], self.config.source_tag)
            self.client.add_tags([target_id], self.config.target_tag)

    def _backup_notes(self, notes: List[Dict[str, Any]]) -> str:
        backup_dir = Path(self.config.backup_root) / now_ts()
        ensure_dir(str(backup_dir))
        save_json(str(backup_dir / "snapshot.json"), notes)
        return str(backup_dir)

    def run(self) -> dict[str, int | str]:
        source_ids = self._find_source_notes()
        source_notes = self.client.get_notes(source_ids)

        if not source_notes:
            logger.info("No new notes found.")
            return {
                "found": 0,
                "created": 0,
                "backup": "",
            }

        payload, valid_ids = self._build_notes(source_notes)
        if self.config.dry_run:
            return {
                "found": len(source_notes),
                "created": 0,
                "planned": len(payload),
                "backup": "",
            }
        backup_dir = self._backup_notes(source_notes)

        if not payload:
            logger.info("No valid notes to create. Found: %d", len(source_notes))
            return {
                "found": len(source_notes),
                "created": 0,
                "backup": backup_dir,
            }

        self.client.create_deck(self.config.target_deck)
        created_ids = self.client.add_notes(payload)
        save_json(
            str(Path(backup_dir) / "created_notes.json"),
            {"source_ids": valid_ids, "created_ids": created_ids},
        )
        self._tag_notes(valid_ids, created_ids)

        summary: Dict[str, int | str] = {
            "found": len(source_notes),
            "created": sum(1 for item in created_ids if item is not None),
            "backup": backup_dir,
        }
        save_json(str(Path(backup_dir) / "run_summary.json"), summary)
        logger.info(
            "Found: %d Created: %d Backup: %s",
            summary["found"],
            summary["created"],
            backup_dir,
        )
        return summary


__all__ = ["InvertConfig", "Inverter"]
