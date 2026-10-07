from copy import deepcopy
from dataclasses import replace

import pytest
from anki_warehouse import load_warehouse
from anki_warehouse.bronze import (
    DECKS,
    DeckExport,
    fetch_live_notes,
    read_export,
)
from anki_warehouse.normalization import ISSUE_PREFIX
from anki_warehouse.quality import (
    _write_flagged_exports,
    run_quality_check,
    sync_issue_tags,
)

from anki_insights.anki import AnkiClient, deck_query

from .conftest import triple


class LiveAnki(AnkiClient):
    def __init__(self):
        super().__init__()
        self.notes = {}
        self.deck_ids = {}
        self.writes = []
        for note_id, (language, (fields, tags)) in enumerate(triple().items(), 1):
            names = (
                ["Front", "Pinyin", "Back", "English"]
                if language == "mandarin"
                else ["Front", "Back", "Hanzi"]
            )
            self.notes[note_id] = {
                "noteId": note_id,
                "modelName": "中文" if language == "mandarin" else "Lang",
                "fields": {
                    name: {"value": value}
                    for name, value in zip(names, fields, strict=True)
                },
                "tags": tags.split(),
            }
            self.deck_ids[deck_query(DECKS[language])] = [note_id]

    def find_notes(self, query):
        return self.deck_ids[query].copy()

    def get_notes(self, ids):
        return deepcopy([self.notes[note_id] for note_id in ids])

    def add_tags(self, ids, tag):
        self.writes.append(("add", ids, tag))
        for note_id in ids:
            self.notes[note_id]["tags"] = sorted(
                set(self.notes[note_id]["tags"]) | {tag}
            )

    def remove_tags(self, ids, tag):
        self.writes.append(("remove", ids, tag))
        for note_id in ids:
            self.notes[note_id]["tags"] = [
                existing for existing in self.notes[note_id]["tags"] if existing != tag
            ]


def test_tag_refresh_is_idempotent_preserves_emojis_and_clears_resolved_flags():
    client = LiveAnki()
    client.notes[2]["tags"] += [ISSUE_PREFIX + "missing_hanzi", "my_tag"]
    snapshot = fetch_live_notes(client, DECKS)
    desired = {1: {ISSUE_PREFIX + "tag_mismatch"}, 2: {ISSUE_PREFIX + "tag_mismatch"}}
    assert sync_issue_tags(client, snapshot, DECKS, desired, dry_run=True) == (0, 0)
    assert client.writes == []
    assert sync_issue_tags(client, snapshot, DECKS, desired) == (2, 1)
    assert set(client.notes[2]["tags"]) == {
        "💎",
        "🦈",
        "my_tag",
        ISSUE_PREFIX + "tag_mismatch",
    }
    assert sync_issue_tags(client, snapshot, DECKS, desired) == (0, 0)
    assert sync_issue_tags(client, snapshot, DECKS, {}) == (0, 2)
    assert set(client.notes[2]["tags"]) == {"💎", "🦈", "my_tag"}


@pytest.mark.parametrize("change", ["text", "tags", "membership", "dedup"])
def test_stale_snapshot_aborts_before_any_tags_change(change):
    client = LiveAnki()
    snapshot = fetch_live_notes(client, DECKS)
    if change == "text":
        client.notes[2]["fields"]["Front"]["value"] = "Edited"
    elif change == "tags":
        client.notes[2]["tags"].append("⭐")
    elif change == "dedup":
        client.notes[1]["tags"].append("token_duplicate")
    else:
        client.deck_ids[deck_query(DECKS["english"])] = []
    with pytest.raises(ValueError, match="changed during"):
        sync_issue_tags(client, snapshot, DECKS, {2: {ISSUE_PREFIX + "tag_mismatch"}})
    assert client.writes == []


def test_dedup_mirroring_does_not_mutate_mandarin_and_respects_dry_run():
    client = LiveAnki()
    client.notes[1]["tags"].append("token_duplicate")
    snapshot = fetch_live_notes(client, DECKS)
    targets = {2: True, 3: True}
    assert sync_issue_tags(
        client, snapshot, DECKS, {}, dedup_targets=targets, dry_run=True
    ) == (0, 0)
    assert client.writes == []
    assert sync_issue_tags(client, snapshot, DECKS, {}, dedup_targets=targets) == (2, 0)
    assert sync_issue_tags(
        client, fetch_live_notes(client, DECKS), DECKS, {}, dedup_targets=targets
    ) == (0, 0)
    assert all("token_duplicate" in note["tags"] for note in client.notes.values())
    with pytest.raises(ValueError, match="only target"):
        sync_issue_tags(
            client, fetch_live_notes(client, DECKS), DECKS, {}, dedup_targets={1: False}
        )
    assert "token_duplicate" in client.notes[1]["tags"]


def test_dedup_edits_during_audit_abort_mirroring():
    client = LiveAnki()
    client.notes[1]["tags"].append("token_duplicate")
    snapshot = fetch_live_notes(client, DECKS)
    client.notes[1]["tags"].remove("token_duplicate")
    with pytest.raises(ValueError, match="changed during"):
        sync_issue_tags(client, snapshot, DECKS, {}, dedup_targets={2: True, 3: True})
    assert client.writes == []


def test_pipeline_copies_and_removes_mandarin_dedup_tags(tmp_path, project):
    pytest.importorskip("duckdb")
    client = LiveAnki()
    client.notes[1]["tags"].append("token_duplicate")
    database, output = tmp_path / "anki.duckdb", tmp_path / "gold"
    result = run_quality_check(database, project, output, DECKS, client=client)
    assert result.success and result.issue_count == 0
    assert result.added_tags == 2
    assert all(
        set(note["tags"]) == {"token_duplicate", "💎", "🦈"}
        for note in client.notes.values()
    )
    english = read_export(
        DeckExport("english", output / "flagged_decks/english.txt", DECKS["english"])
    )
    assert set(english[0].tags.split()) == {"token_duplicate", "💎", "🦈"}
    client.notes[1]["tags"].remove("token_duplicate")
    result = run_quality_check(database, project, output, DECKS, client=client)
    assert result.success and result.removed_tags == 2
    assert all(set(note["tags"]) == {"💎", "🦈"} for note in client.notes.values())


def test_only_live_snapshot_and_owned_tags_can_be_written():
    client = LiveAnki()
    snapshot = fetch_live_notes(client, DECKS)
    for invalid in [{99: {ISSUE_PREFIX + "tag_mismatch"}}, {2: {"💎"}}]:
        with pytest.raises(ValueError):
            sync_issue_tags(client, snapshot, DECKS, invalid)
    with pytest.raises(ValueError):
        sync_issue_tags(
            client, [replace(note, note_id=None) for note in snapshot], DECKS, {}
        )
    assert client.writes == []


def test_failed_dbt_checks_tag_live_notes_and_resolved_checks_remove_flags(
    tmp_path, project
):
    pytest.importorskip("duckdb")
    client = LiveAnki()
    client.notes[2]["fields"]["Front"]["value"] = "Wrong"
    client.notes[2]["tags"] = ["💎"]
    database, output = tmp_path / "anki.duckdb", tmp_path / "gold"
    result = run_quality_check(database, project, output, DECKS, client=client)
    assert not result.success
    assert result.flagged_notes == 3
    assert result.added_tags == 5
    for note_id in [1, 2, 3]:
        assert ISSUE_PREFIX + "tag_mismatch" in client.notes[note_id]["tags"]
    for note_id in [1, 2]:
        assert (
            ISSUE_PREFIX + "english_translation_mismatch"
            in client.notes[note_id]["tags"]
        )
    assert ISSUE_PREFIX + "english_translation_mismatch" not in client.notes[3]["tags"]
    flagged = read_export(
        DeckExport("english", output / "flagged_decks/english.txt", DECKS["english"])
    )
    assert set(flagged[0].tags.split()) == set(client.notes[2]["tags"])
    assert "tag_mismatch" in (output / "quality_issues.csv").read_text()
    client.notes[2]["fields"]["Front"]["value"] = "Hello"
    client.notes[2]["tags"].append("🦈")
    result = run_quality_check(database, project, output, DECKS, client=client)
    assert result.success
    assert result.removed_tags == 5
    assert all(set(note["tags"]) == {"💎", "🦈"} for note in client.notes.values())


def test_dbt_execution_errors_never_change_anki_tags(tmp_path, monkeypatch):
    pytest.importorskip("duckdb")
    client = LiveAnki()
    monkeypatch.setattr("anki_warehouse.quality._dbt", lambda *args: 2)
    with pytest.raises(ValueError, match="models failed"):
        run_quality_check(
            tmp_path / "anki.duckdb",
            tmp_path / "dbt",
            tmp_path / "gold",
            DECKS,
            client=client,
        )
    assert client.writes == []


def test_offline_check_emits_tagged_copies_without_connecting_to_anki(
    exports, tmp_path, project, monkeypatch
):
    pytest.importorskip("duckdb")
    database = tmp_path / "anki.duckdb"
    load_warehouse(exports, database)

    def unexpected_connection(*args):
        pytest.fail("Offline checks must not access Anki")

    monkeypatch.setattr(
        "anki_warehouse.quality.fetch_live_notes", unexpected_connection
    )
    result = run_quality_check(
        database, project, tmp_path / "gold", DECKS, offline=True
    )
    assert result.success
    assert result.added_tags == result.removed_tags == 0
    output = read_export(
        DeckExport(
            "mandarin", tmp_path / "gold/flagged_decks/mandarin.txt", DECKS["mandarin"]
        )
    )
    assert output[0].tags == "💎 🦈"


def test_empty_decks_remove_stale_flagged_exports(tmp_path):
    snapshot = fetch_live_notes(LiveAnki(), DECKS)
    _write_flagged_exports(snapshot, {}, tmp_path)
    _write_flagged_exports(
        [note for note in snapshot if note.language == "mandarin"], {}, tmp_path
    )
    assert (tmp_path / "flagged_decks/mandarin.txt").is_file()
    assert not (tmp_path / "flagged_decks/english.txt").exists()
    assert not (tmp_path / "flagged_decks/indonesian.txt").exists()


@pytest.mark.parametrize("collision", ["database", "report_source", "export_source"])
def test_output_collisions_abort_without_overwriting_files(
    exports, tmp_path, monkeypatch, collision
):
    pytest.importorskip("duckdb")
    output = tmp_path / "gold"
    output.mkdir()
    database = (
        output / "quality_issues.csv"
        if collision == "database"
        else tmp_path / "anki.duckdb"
    )
    if collision != "database":
        target = output / (
            "quality_issues.csv"
            if collision == "report_source"
            else "flagged_decks/english.txt"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        exports[0].path.rename(target)
        exports[0] = replace(exports[0], path=target)
    load_warehouse(exports, database)
    originals = {
        path: path.read_bytes() for path in [database, *(item.path for item in exports)]
    }
    monkeypatch.setattr(
        "anki_warehouse.quality._dbt",
        lambda *args: pytest.fail("Collision must abort before dbt"),
    )
    with pytest.raises(ValueError, match="must not overwrite"):
        run_quality_check(database, tmp_path / "dbt", output, DECKS, offline=True)
    assert all(path.read_bytes() == content for path, content in originals.items())


def test_audit_retains_and_reports_unresolved_pinyin_failure(tmp_path, project):
    import duckdb

    client = LiveAnki()
    client.notes[1]["tags"].append(ISSUE_PREFIX + "pinyin_error")
    database, output = tmp_path / "anki.duckdb", tmp_path / "gold"
    result = run_quality_check(database, project, output, DECKS, client=client)
    assert not result.success
    assert result.issue_count == result.flagged_notes == 1
    assert result.added_tags == result.removed_tags == 0
    assert ISSUE_PREFIX + "pinyin_error" in client.notes[1]["tags"]
    assert "pinyin_error" in (output / "quality_issues.csv").read_text()
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.sql(
            "select count(*) from gold.validated_translations"
        ).fetchone() == (0,)


def test_pinyin_diagnostic_change_during_audit_invalidates_snapshot():
    client = LiveAnki()
    snapshot = fetch_live_notes(client, DECKS)
    client.notes[1]["tags"].append(ISSUE_PREFIX + "pinyin_error")
    with pytest.raises(ValueError, match="changed during"):
        sync_issue_tags(client, snapshot, DECKS, {})
    assert client.writes == []


@pytest.mark.parametrize(
    "contents",
    [
        "{",
        "[]",
        "{}",
        '{"results": {}}',
        '{"results": [null]}',
        '{"results": [{}]}',
        '{"results": [{"status": []}]}',
    ],
)
def test_malformed_dbt_results_fail_clearly_without_tag_writes(
    tmp_path, monkeypatch, contents
):
    client = LiveAnki()
    project = tmp_path / "dbt"
    target = project / "target"
    target.mkdir(parents=True)

    def fake_dbt(database, project, command):
        if command == "test":
            (target / "run_results.json").write_text(contents)
        return 0

    monkeypatch.setattr("anki_warehouse.quality._dbt", fake_dbt)
    with pytest.raises(ValueError, match="dbt .*no Anki tags changed"):
        run_quality_check(
            tmp_path / "notes.duckdb", project, tmp_path / "gold", DECKS, client=client
        )
    assert client.writes == []
