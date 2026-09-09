from typing import Any, Dict, List, Optional

from anki_insights.invert import InvertConfig, Inverter


class FakeAnkiClient:
    def __init__(self) -> None:
        self.notes: List[Dict[str, Any]] = [
            {
                "noteId": 1,
                "fields": {
                    "Front": {"value": "uno"},
                    "Back": {"value": "one"},
                },
            },
            {
                "noteId": 2,
                "fields": {
                    "Front": {"value": "dos"},
                    "Back": {"value": "two"},
                },
            },
        ]
        self.created: List[Dict[str, Any]] = []
        self.deck: str = ""
        self.tags: tuple[List[int], str] | None = None

    def find_notes(self, query: str) -> List[int]:
        return [note["noteId"] for note in self.notes]

    def get_notes(self, note_ids: List[int]) -> List[Dict[str, Any]]:
        return [note for note in self.notes if note["noteId"] in note_ids]

    def create_deck(self, deck_name: str) -> None:
        self.deck = deck_name

    def add_notes(self, notes: List[Dict[str, Any]]) -> List[Optional[int]]:
        self.created = notes
        return [101, 102]

    def add_tags(self, note_ids: List[int], tag: str) -> None:
        self.tags = (note_ids, tag)


def test_inverter_builds_notes_and_summary(monkeypatch, tmp_path):
    cfg = InvertConfig(
        anki_url="http://localhost:8765",
        source_deck="source",
        target_deck="target",
        backup_root=str(tmp_path),
    )

    inverter = Inverter(cfg)
    monkeypatch.setattr(inverter, "client", FakeAnkiClient())

    summary = inverter.run()

    assert summary["found"] == 2
    assert summary["created"] == 2
    assert summary["backup"].startswith(str(tmp_path))


def test_inverter_no_notes_returns_empty_backup(monkeypatch, tmp_path):
    cfg = InvertConfig(
        anki_url="http://localhost:8765",
        source_deck="source",
        target_deck="target",
        backup_root=str(tmp_path),
    )

    class EmptyClient(FakeAnkiClient):
        def find_notes(self, query: str) -> List[int]:
            return []

        def get_notes(self, note_ids: List[int]) -> List[Dict[str, Any]]:
            return []

    inverter = Inverter(cfg)
    monkeypatch.setattr(inverter, "client", EmptyClient())

    summary = inverter.run()

    assert summary["found"] == 0
    assert summary["created"] == 0
    assert summary["backup"] == ""


def test_inverter_skips_notes_with_missing_fields(monkeypatch, tmp_path):
    cfg = InvertConfig(
        anki_url="http://localhost:8765",
        source_deck="source",
        target_deck="target",
        backup_root=str(tmp_path),
    )

    class PartialClient(FakeAnkiClient):
        def __init__(self) -> None:
            self.notes = [
                {
                    "noteId": 1,
                    "fields": {
                        "Front": {"value": "only front"},
                        "Back": {"value": ""},
                    },
                },
                {
                    "noteId": 2,
                    "fields": {
                        "Front": {"value": "valid"},
                        "Back": {"value": "back"},
                    },
                },
            ]
            self.created = []
            self.deck = ""
            self.tags = None

        def add_notes(self, notes: List[Dict[str, Any]]) -> List[Optional[int]]:
            self.created = notes
            return [101] * len(notes)

    inverter = Inverter(cfg)
    monkeypatch.setattr(inverter, "client", PartialClient())

    summary = inverter.run()

    assert summary["found"] == 2
    assert summary["created"] == 1


def test_inverter_preview_makes_no_changes(monkeypatch, tmp_path):
    cfg = InvertConfig(
        "http://test", "source", "target", backup_root=str(tmp_path), dry_run=True
    )
    inverter = Inverter(cfg)
    client = FakeAnkiClient()
    monkeypatch.setattr(inverter, "client", client)
    result = inverter.run()
    assert result["planned"] == 2
    assert result["created"] == 0
    assert client.created == []
    assert client.deck == ""
    assert client.tags is None
    assert list(tmp_path.iterdir()) == []


def test_partial_creation_journals_mapping_and_only_tags_successes(
    monkeypatch, tmp_path
):
    import json
    from pathlib import Path
    from unittest.mock import Mock

    inverter = Inverter(
        InvertConfig("http://test", "source", "target", backup_root=str(tmp_path))
    )
    client = FakeAnkiClient()
    client.add_notes = Mock(return_value=[101, None])
    client.add_tags = Mock()
    monkeypatch.setattr(inverter, "client", client)
    result = inverter.run()
    assert result["created"] == 1
    assert client.add_tags.call_count == 2
    client.add_tags.assert_any_call([1], "copied_source")
    mapping = json.loads((Path(result["backup"]) / "created_notes.json").read_text())
    assert mapping == {"source_ids": [1, 2], "created_ids": [101, None]}
