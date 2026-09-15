import json
import re
import shlex
from pathlib import Path
from unittest.mock import Mock

import pytest

from anki_insights.anki import AnkiClientError
from anki_insights.invert import InvertConfig, Inverter
from tests.helpers import note


def test_inverter_builds_notes_and_summary(client, tmp_path):
    client.notes = [note(1, "uno", "one"), note(2, "dos", "two")]
    config = InvertConfig("unused", "source", "target", backup_root=str(tmp_path))
    summary = Inverter(config, client=client).run()
    assert summary["found"] == 2
    assert summary["created"] == 2
    assert summary["backup"].startswith(str(tmp_path))


def test_invert_preserves_html_skips_empty_and_tags_only_successes(client, tmp_path):
    client.notes = [
        note(1, " <b>uno</b> ", " one "),
        note(2, "dos", "two"),
        note(3, "", "three"),
    ]
    client.create_results = [101, None]
    config = InvertConfig("unused", "source", "target", backup_root=str(tmp_path))
    result = Inverter(config, client=client).run()
    assert client.queries == [r'deck:"source" -tag:"copied\_source"']
    assert client.created[0]["fields"] == {"Front": "one", "Back": "<b>uno</b>"}
    assert client.created[0]["options"] == {"allowDuplicate": True}
    assert all(item["tags"] == ["copied_inverted"] for item in client.created)
    assert len(client.created) == 2
    assert client.tags == [([1], "copied_source")]
    assert result["found"] == 3
    assert result["created"] == 1
    backup = Path(result["backup"])
    assert json.loads((backup / "snapshot.json").read_text()) == client.notes
    assert json.loads((backup / "run_summary.json").read_text()) == result


def test_empty_inversion_writes_distinct_backups_without_mutations(client, tmp_path):
    inverter = Inverter(
        InvertConfig("unused", "source", "target", backup_root=str(tmp_path)),
        client=client,
    )
    first, second = inverter.run(), inverter.run()
    assert first["backup"] != second["backup"]
    assert Path(first["backup"], "snapshot.json").exists()
    assert first["created"] == 0
    assert client.decks == client.created == client.tags == []


@pytest.mark.parametrize(
    "target", ["source", "SOURCE", "source::reverse", "SOURCE::a::b"]
)
def test_repeated_inversion_does_not_copy_its_own_targets(
    client, tmp_path, monkeypatch, target
):
    client.notes = [note(1, "one", "uno")]
    tags_by_id = {1: set()}
    add_notes = client.add_notes

    def create_notes(payload):
        created_ids = add_notes(payload)
        for note_id, item in zip(created_ids, payload, strict=True):
            client.notes.append(
                note(note_id, item["fields"]["Front"], item["fields"]["Back"])
            )
            tags_by_id[note_id] = set(item["tags"])
        return created_ids

    def find_notes(query):
        client.queries.append(query)
        excluded = {
            re.sub(r"\\(.)", r"\1", term.removeprefix("-tag:"))
            for term in shlex.split(query)
            if term.startswith("-tag:")
        }
        for note_ids, tag in client.tags:
            for note_id in note_ids:
                tags_by_id[note_id].add(tag)
        return [note_id for note_id, tags in tags_by_id.items() if not tags & excluded]

    monkeypatch.setattr(client, "add_notes", create_notes)
    monkeypatch.setattr(client, "find_notes", find_notes)
    inverter = Inverter(
        InvertConfig("unused", "source", target, backup_root=str(tmp_path)),
        client=client,
    )
    assert inverter.run()["created"] == 1
    assert inverter.run()["created"] == 0
    assert len(client.created) == 1


@pytest.mark.parametrize("target", ["other", "source-reverse", "source2::reverse"])
def test_unrelated_target_preserves_source_selection(client, tmp_path, target):
    Inverter(
        InvertConfig("unused", "source", target, backup_root=str(tmp_path)),
        client=client,
    ).run()
    assert client.queries == [r'deck:"source" -tag:"copied\_source"']


def test_inversion_tags_each_batch_before_creating_the_next(
    client, tmp_path, monkeypatch
):
    client.batch_size = 1
    client.notes = [note(1, "one", "uno"), note(2, "two", "dos")]
    add_notes = client.add_notes

    def fail_second_batch(notes):
        if client.created:
            assert client.tags == [([1], "copied_source")]
            raise AnkiClientError("second batch failed")
        return add_notes(notes)

    monkeypatch.setattr(client, "add_notes", Mock(side_effect=fail_second_batch))
    with pytest.raises(AnkiClientError, match="second batch"):
        Inverter(
            InvertConfig("unused", "a", "b", backup_root=str(tmp_path)), client=client
        ).run()
    backup = next(tmp_path.iterdir())
    assert json.loads((backup / "snapshot.json").read_text()) == client.notes
    assert [
        json.loads(line) for line in (backup / "created.jsonl").read_text().splitlines()
    ] == [
        {"source": 1, "target": 101},
    ]


def test_creation_journal_survives_tagging_failure(client, tmp_path, monkeypatch):
    client.notes = [note(1, "one", "uno")]
    monkeypatch.setattr(
        client, "add_tags", Mock(side_effect=AnkiClientError("tags failed"))
    )
    with pytest.raises(AnkiClientError, match="tags failed"):
        Inverter(
            InvertConfig("unused", "a", "b", backup_root=str(tmp_path)), client=client
        ).run()
    journal = next(tmp_path.glob("*/created.jsonl"))
    assert json.loads(journal.read_text()) == {"source": 1, "target": 101}
    assert client.created[0]["tags"] == ["copied_inverted"]


def test_backup_failure_prevents_collection_changes(client, tmp_path):
    blocked = tmp_path / "not_a_directory"
    blocked.write_text("occupied")
    client.notes = [note(1, "one", "uno")]
    with pytest.raises(OSError):
        Inverter(
            InvertConfig("unused", "a", "b", backup_root=str(blocked)), client=client
        ).run()
    assert client.decks == client.created == client.tags == []


@pytest.mark.parametrize(
    "fields",
    [
        {"front_field": "Back"},
        {"front_field": ""},
        {"back_field": "   "},
    ],
)
def test_inversion_rejects_ambiguous_or_empty_fields(fields):
    with pytest.raises(ValueError, match="field"):
        InvertConfig("unused", "source", "target", **fields)


@pytest.mark.parametrize(
    "tags",
    [
        {"source_tag": ""},
        {"source_tag": "two tags"},
        {"target_tag": "tag\nother"},
    ],
)
def test_inversion_requires_single_tags(tags):
    with pytest.raises(ValueError, match="tag"):
        InvertConfig("unused", "source", "target", **tags)
