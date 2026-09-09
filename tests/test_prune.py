from typing import Any, Dict, List

import pytest

from anki_insights.prune import CardLengthFilter, PruneConfig, prune_long_cards


@pytest.fixture(autouse=True)
def isolated_outputs(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)


class FakeAnkiClient:
    def __init__(self, notes: List[Dict[str, Any]]) -> None:
        self.notes: List[Dict[str, Any]] = notes
        self.deleted: List[int] = []

    def find_notes(self, query: str) -> List[int]:
        return [note["noteId"] for note in self.notes]

    def get_notes(self, note_ids: List[int]) -> List[Dict[str, Any]]:
        return [note for note in self.notes if note["noteId"] in note_ids]

    def delete_notes(self, note_ids: List[int]) -> None:
        self.deleted.extend(note_ids)


def _note(note_id: int, front: str, back: str) -> Dict[str, Any]:
    return {
        "noteId": note_id,
        "fields": {
            "Front": {"value": front},
            "Back": {"value": back},
        },
    }


def test_card_length_filter_flags_long_front():
    card_filter = CardLengthFilter(max_words=10)
    long_front = " ".join(f"word{i}" for i in range(11))
    notes = [_note(1, long_front, "short back")]

    candidates = card_filter.find_over_limit(notes)

    assert len(candidates) == 1
    assert candidates[0].note_id == 1
    assert candidates[0].field_name == "Front"
    assert candidates[0].word_count == 11


def test_card_length_filter_flags_long_back():
    card_filter = CardLengthFilter(max_words=10)
    long_back = " ".join(f"word{i}" for i in range(12))
    notes = [_note(1, "short front", long_back)]

    candidates = card_filter.find_over_limit(notes)

    assert len(candidates) == 1
    assert candidates[0].field_name == "Back"
    assert candidates[0].word_count == 12


def test_card_length_filter_keeps_short_notes():
    card_filter = CardLengthFilter(max_words=10)
    notes = [_note(1, "short front", "short back")]

    candidates = card_filter.find_over_limit(notes)

    assert candidates == []


def test_card_length_filter_reports_worse_offending_field():
    card_filter = CardLengthFilter(max_words=10)
    long_front = " ".join(f"f{i}" for i in range(11))
    longer_back = " ".join(f"b{i}" for i in range(20))
    notes = [_note(1, long_front, longer_back)]

    candidates = card_filter.find_over_limit(notes)

    assert len(candidates) == 1
    assert candidates[0].field_name == "Back"
    assert candidates[0].word_count == 20


def test_card_length_filter_strips_html_before_counting():
    card_filter = CardLengthFilter(max_words=3)
    notes = [_note(1, "<b>one</b> <i>two</i> three four", "ok")]

    candidates = card_filter.find_over_limit(notes)

    assert len(candidates) == 1
    assert candidates[0].word_count == 4


def test_prune_long_cards_deletes_over_limit_notes(monkeypatch):
    long_front = " ".join(f"word{i}" for i in range(11))
    notes = [
        _note(1, long_front, "short"),
        _note(2, "short front", "short back"),
    ]
    fake_client = FakeAnkiClient(notes)
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: fake_client)

    config = PruneConfig(anki_url="http://localhost:8765", deck_name="MyDeck")
    result = prune_long_cards(config)

    assert result.checked == 2
    assert result.removed_ids == [1]
    assert fake_client.deleted == [1]


def test_prune_long_cards_dry_run_does_not_delete(monkeypatch):
    long_front = " ".join(f"word{i}" for i in range(11))
    notes = [_note(1, long_front, "short")]
    fake_client = FakeAnkiClient(notes)
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: fake_client)

    config = PruneConfig(
        anki_url="http://localhost:8765", deck_name="MyDeck", dry_run=True
    )
    result = prune_long_cards(config)

    assert result.removed_ids == [1]
    assert fake_client.deleted == []


def test_prune_long_cards_respects_custom_max_words(monkeypatch):
    notes = [_note(1, "one two three four five", "short")]
    fake_client = FakeAnkiClient(notes)
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: fake_client)

    config = PruneConfig(
        anki_url="http://localhost:8765", deck_name="MyDeck", max_words=3
    )
    result = prune_long_cards(config)

    assert result.removed_ids == [1]


def test_prune_long_cards_no_notes(monkeypatch):
    fake_client = FakeAnkiClient([])
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: fake_client)

    config = PruneConfig(anki_url="http://localhost:8765", deck_name="Empty")
    result = prune_long_cards(config)

    assert result.checked == 0
    assert result.removed_ids == []
    assert fake_client.deleted == []


def test_prune_snapshots_before_deletion(monkeypatch, tmp_path):
    from pathlib import Path

    from anki_insights.collection import load_notes

    notes = [_note(1, "one two three", "short")]
    client = FakeAnkiClient(notes)

    def delete(ids):
        snapshots = list(tmp_path.rglob("snapshot.json"))
        assert len(snapshots) == 1
        assert load_notes(snapshots[0]) == notes
        client.deleted.extend(ids)

    client.delete_notes = delete
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: client)
    result = prune_long_cards(
        PruneConfig("http://test", "a", max_words=2, backup_root=str(tmp_path))
    )
    assert Path(result.backup).exists()
    assert client.deleted == [1]


def test_snapshot_failure_aborts_deletion(monkeypatch):
    from unittest.mock import Mock

    import pytest

    client = FakeAnkiClient([_note(1, "one two three", "short")])
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: client)
    monkeypatch.setattr(
        "anki_insights.prune.snapshot_notes", Mock(side_effect=OSError("disk full"))
    )
    with pytest.raises(OSError, match="disk full"):
        prune_long_cards(PruneConfig("http://test", "a", max_words=2))
    assert client.deleted == []


def test_mandarin_pruning_counts_words_and_html_boundaries():
    candidates = CardLengthFilter(2, language="zh").find_over_limit(
        [_note(1, "学习<br>学习<br>学习", "short")]
    )
    assert candidates[0].word_count == 3
