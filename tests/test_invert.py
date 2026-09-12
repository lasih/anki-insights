from anki_insights.invert import InvertConfig, Inverter


class FakeAnkiClient:
    def __init__(self):
        self.notes = [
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
        self.created = []

    def find_notes(self, query):
        return [note["noteId"] for note in self.notes]

    def get_notes(self, note_ids):
        return [note for note in self.notes if note["noteId"] in note_ids]

    def create_deck(self, deck_name):
        self.deck = deck_name

    def add_notes(self, notes):
        self.created = notes
        return [101, 102]

    def add_tags(self, note_ids, tag):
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


def test_invert_preserves_html_skips_empty_and_tags_only_successes(client, tmp_path):
    import json
    from pathlib import Path

    from tests.conftest import note

    client.notes = [
        note(1, " <b>uno</b> ", " one "),
        note(2, "dos", "two"),
        note(3, "", "three"),
    ]
    client.create_results = [101, None]
    config = InvertConfig("unused", "source", "target", backup_root=str(tmp_path))
    result = Inverter(config, client=client).run()
    assert client.queries == ['deck:"source" -tag:copied_source']
    assert client.created[0]["fields"] == {"Front": "one", "Back": "<b>uno</b>"}
    assert client.created[0]["options"] == {"allowDuplicate": True}
    assert len(client.created) == 2
    assert client.tags == [([1], "copied_source"), ([101], "copied_inverted")]
    assert result["found"] == 3
    assert result["created"] == 1
    backup = Path(result["backup"])
    assert json.loads((backup / "snapshot.json").read_text()) == client.notes
    assert json.loads((backup / "run_summary.json").read_text()) == result


def test_empty_inversion_writes_distinct_backups_without_mutations(client, tmp_path):
    from pathlib import Path

    inverter = Inverter(
        InvertConfig("unused", "source", "target", backup_root=str(tmp_path)),
        client=client,
    )
    first, second = inverter.run(), inverter.run()
    assert first["backup"] != second["backup"]
    assert Path(first["backup"], "snapshot.json").exists()
    assert first["created"] == 0
    assert client.decks == client.created == client.tags == []
