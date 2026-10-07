"""Exercise real planning/writeback against a stateful AnkiConnect stand-in."""

from copy import deepcopy

import pytest
from anki_warehouse.bronze import DECKS, discover_decks, fetch_live_notes
from anki_warehouse.normalization import ISSUE_PREFIX
from anki_warehouse.sync import build_plan, model_fields, run_sync

from anki_insights.anki import AnkiClient, AnkiClientError, deck_query


class SyncAnki(AnkiClient):
    def __init__(self, *, sequence=True):
        super().__init__()
        self.names = ["🇨🇳", *DECKS.values()]
        self.models = {
            "中文": ["Front", "Pinyin", "Back", "English"],
            "Lang": ["Front", "Back", "Hanzi"],
        }
        self.notes = {}
        self.deck_ids = {}
        self.writes = []
        for note_id, (language, values) in enumerate(
            [
                ("mandarin", ["你好", "ni3 hao3", "Halo", "Hello"]),
                ("english", ["Hello", "Halo", "你好"]),
                ("indonesian", ["Halo", "Hello", "你好"]),
            ],
            1,
        ):
            model = "中文" if language == "mandarin" else "Lang"
            self.notes[note_id] = {
                "noteId": note_id,
                "modelName": model,
                "fields": {
                    name: {"value": value}
                    for name, value in zip(self.models[model], values, strict=True)
                },
                "tags": ["💎", "🦈"],
            }
            self.deck_ids[deck_query(DECKS[language])] = [note_id]
        if sequence:
            for names in self.models.values():
                names.append("Sequence")
            for note in self.notes.values():
                note["fields"]["Sequence"] = {"value": "000001"}

    def find_notes(self, query):
        return self.deck_ids[query].copy()

    def get_notes(self, ids):
        return deepcopy([self.notes[note_id] for note_id in ids])

    def deck_names(self):
        return self.names.copy()

    def model_field_names(self, model):
        return self.models[model].copy()

    def add_model_field(self, model, field):
        self.writes.append(("model_field", model, field))
        if field not in self.models[model]:
            self.models[model].append(field)
            for note in self.notes.values():
                if note["modelName"] == model:
                    note["fields"][field] = {"value": ""}

    def update_note_fields(self, note_id, fields):
        self.writes.append(("fields", note_id, fields))
        for name, value in fields.items():
            assert name in self.notes[note_id]["fields"]
            self.notes[note_id]["fields"][name]["value"] = value

    def add_tags(self, ids, tags):
        self.writes.append(("tags_add", ids, tags))
        for note_id in ids:
            self.notes[note_id]["tags"] = sorted(
                set(self.notes[note_id]["tags"]) | set(tags.split())
            )

    def remove_tags(self, ids, tags):
        self.writes.append(("tags_remove", ids, tags))
        for note_id in ids:
            self.notes[note_id]["tags"] = sorted(
                set(self.notes[note_id]["tags"]) - set(tags.split())
            )

    def add_notes(self, additions):
        result = []
        for addition in additions:
            assert addition["modelName"] == "Lang"
            note_id = max(self.notes) + 1
            self.writes.append(("create", note_id, deepcopy(addition)))
            self.notes[note_id] = {
                "noteId": note_id,
                "modelName": addition["modelName"],
                "fields": {
                    name: {"value": value} for name, value in addition["fields"].items()
                },
                "tags": addition["tags"].copy(),
            }
            self.deck_ids[deck_query(addition["deckName"])].append(note_id)
            result.append(note_id)
        return result


class Converter:
    def convert(self, text):
        return "ni3 hao3"


def sync(client, tmp_path, **kwargs):
    return run_sync(
        client,
        tmp_path / "anki.duckdb",
        bronze_dir=tmp_path / "bronze",
        backup_dir=tmp_path / "backups",
        converter=Converter(),
        **kwargs,
    )


def drop_language(client, language):
    ids = client.deck_ids[deck_query(DECKS[language])]
    for note_id in ids:
        del client.notes[note_id]
    ids.clear()


def test_creates_missing_lang_counterparts_inherits_tags_and_reruns_without_writes(
    tmp_path,
):
    client = SyncAnki()
    drop_language(client, "english")
    drop_language(client, "indonesian")
    client.notes[1]["fields"]["Pinyin"]["value"] = "manual typo"
    client.notes[1]["tags"] += ["token_duplicate", ISSUE_PREFIX + "missing_english"]
    result = sync(client, tmp_path)
    assert (result.updated, result.created) == (1, 2)
    notes = {n.language: n for n in fetch_live_notes(client, DECKS)}
    assert notes["mandarin"].pinyin == "ni3 hao3"
    assert notes["mandarin"].note_type == "中文"
    assert notes["indonesian"].front == notes["english"].back == "Halo"
    assert notes["english"].front == notes["indonesian"].back == "Hello"
    for language in ("indonesian", "english"):
        assert notes[language].hanzi == "你好"
        assert notes[language].note_type == "Lang"
        assert set(notes[language].tags.split()) == {"💎", "🦈"}
    assert "token_duplicate" not in notes["mandarin"].tags.split()
    assert (tmp_path / "bronze/live.json").is_file()
    assert (result.run_dir / "before.json").is_file()
    assert (result.run_dir / "after.json").is_file()
    client.writes.clear()
    assert sync(client, tmp_path).created == 0
    assert client.writes == []


def test_reconciles_existing_counterparts_by_hanzi_without_recreating_notes(tmp_path):
    client = SyncAnki()
    client.notes[2]["fields"]["Front"]["value"] = "Wrong"
    client.notes[2]["fields"]["Hanzi"]["value"] = "<b>你 好！</b>"
    client.notes[2]["tags"] = ["outdated", ISSUE_PREFIX + "tag_mismatch"]
    result = sync(client, tmp_path)
    assert (result.updated, result.created) == (1, 0)
    assert set(client.notes) == {1, 2, 3}
    assert client.notes[2]["fields"]["Front"]["value"] == "Hello"
    assert client.notes[2]["fields"]["Hanzi"]["value"] == "你好"
    assert set(client.notes[2]["tags"]) == {"💎", "🦈", ISSUE_PREFIX + "tag_mismatch"}


def test_dry_run_saves_plan_and_raw_snapshot_but_never_writes(tmp_path):
    client = SyncAnki()
    drop_language(client, "english")
    before = deepcopy(client.notes)
    result = sync(client, tmp_path, dry_run=True)
    assert result.created == 1 and result.dry_run
    assert (result.run_dir / "plan.json").is_file()
    assert client.notes == before and client.writes == []


@pytest.mark.parametrize(
    "problem",
    ["duplicate", "blank_anchor", "blank_translation", "wrong_model", "wrong_fields"],
)
def test_invalid_snapshot_only_writes_diagnostic_tags(tmp_path, problem):
    client = SyncAnki()
    if problem == "duplicate":
        client.notes[4] = deepcopy(client.notes[1])
        client.notes[4]["noteId"] = 4
        client.notes[4]["fields"]["Front"]["value"] = "你 好！"
        client.deck_ids[deck_query(DECKS["mandarin"])].append(4)
    elif problem == "blank_anchor":
        client.notes[3]["fields"]["Hanzi"]["value"] = ""
    elif problem == "blank_translation":
        client.notes[1]["fields"]["English"]["value"] = "<br>"
    elif problem == "wrong_model":
        client.notes[2]["modelName"] = "中文"
    else:
        client.models["Lang"].append("Extra")
    with pytest.raises(ValueError):
        sync(client, tmp_path)
    assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)
    if problem != "wrong_fields":
        assert client.writes


def test_detects_snapshot_change_before_writing(tmp_path):
    client = SyncAnki()

    class EditingConverter:
        def convert(self, text):
            client.notes[1]["fields"]["Front"]["value"] = "Edited during planning"
            return "ni3 hao3"

    with pytest.raises(ValueError, match="changed during"):
        run_sync(
            client,
            tmp_path / "anki.duckdb",
            bronze_dir=tmp_path / "bronze",
            backup_dir=tmp_path / "backups",
            converter=EditingConverter(),
        )
    assert client.writes == []


def test_partial_creation_is_reconciled_on_rerun(tmp_path, monkeypatch):
    client = SyncAnki()
    drop_language(client, "english")
    drop_language(client, "indonesian")
    add = client.add_notes
    calls = 0

    def fail_after_creation(notes):
        nonlocal calls
        calls += 1
        if calls == 1:
            add(notes[:1])
            raise AnkiClientError("Timeout after server committed")
        return add(notes)

    monkeypatch.setattr(client, "add_notes", fail_after_creation)
    with pytest.raises(AnkiClientError, match="Timeout"):
        sync(client, tmp_path)
    assert len(client.notes) == 2
    assert sync(client, tmp_path).created == 1
    assert len(client.notes) == 3


def test_refused_creation_or_silent_field_failure_is_not_reported_as_success(
    tmp_path, monkeypatch
):
    client = SyncAnki()
    drop_language(client, "english")
    monkeypatch.setattr(client, "add_notes", lambda notes: [None])
    with pytest.raises(AnkiClientError, match="refused"):
        sync(client, tmp_path)
    client = SyncAnki()
    client.notes[1]["fields"]["Pinyin"]["value"] = "wrong"
    monkeypatch.setattr(client, "update_note_fields", lambda *args: None)
    with pytest.raises(AnkiClientError, match="verification"):
        sync(client, tmp_path)


def test_identical_translations_with_distinct_hanzi_are_created():
    client = SyncAnki()
    drop_language(client, "english")
    drop_language(client, "indonesian")
    client.notes[4] = deepcopy(client.notes[1])
    client.notes[4]["noteId"] = 4
    client.notes[4]["fields"]["Front"]["value"] = "您好"
    client.deck_ids[deck_query(DECKS["mandarin"])].append(4)
    plan = build_plan(
        fetch_live_notes(client, DECKS), DECKS, model_fields(client), Converter()
    )
    assert len(plan.additions) == 4
    assert all(
        n["modelName"] == "Lang" and n["options"]["allowDuplicate"]
        for n in plan.additions
    )
    assert {n["fields"]["Hanzi"] for n in plan.additions} == {"你好", "您好"}


def test_flag_discovery_handles_names_subdecks_ambiguity_and_explicit_overrides():
    client = SyncAnki()
    client.names = [
        "Learning::🇨🇳 Mandarin",
        "Learning::🇨🇳 Mandarin::HSK",
        "🇦🇺 English",
        "🇮🇩 Indonesian",
    ]
    assert discover_decks(client)["mandarin"] == "Learning::🇨🇳 Mandarin"
    client.names.append("Other 🇨🇳")
    with pytest.raises(ValueError, match="one 🇨🇳"):
        discover_decks(client)
    assert discover_decks(client, {"mandarin": "Other 🇨🇳"})["mandarin"] == "Other 🇨🇳"
    with pytest.raises(ValueError, match="does not exist"):
        discover_decks(client, {"mandarin": "Absent"})
    with pytest.raises(ValueError, match="overlap"):
        discover_decks(client, {"mandarin": "Other 🇨🇳", "english": "Other 🇨🇳"})


@pytest.mark.parametrize("parent", ["🇨🇳", "Learning::🇨🇳 Chinese"])
def test_flag_discovery_prefers_language_subdecks_over_parent_and_old_roots(parent):
    client = SyncAnki()
    expected = {
        "mandarin": f"{parent}::🇨🇳 Mandarin",
        "english": f"{parent}::🇦🇺 English",
        "indonesian": f"{parent}::🇮🇩 Indonesian",
    }
    client.names = [
        parent,
        *expected.values(),
        f"{expected['mandarin']}::HSK",
        f"{expected['english']}::Phrases",
        "🇦🇺",
        "🇮🇩",
    ]
    assert discover_decks(client) == expected
    assert discover_decks(client, {"mandarin": expected["mandarin"]}) == expected
    with pytest.raises(ValueError, match="overlap"):
        discover_decks(client, {**expected, "mandarin": parent})


def test_flag_discovery_still_supports_separate_language_roots():
    client = SyncAnki()
    expected = {"mandarin": "🇨🇳", "english": "🇦🇺", "indonesian": "🇮🇩"}
    client.names = list(expected.values())
    assert discover_decks(client) == expected


def test_multiple_chinese_parents_require_an_explicit_mandarin_deck():
    client = SyncAnki()
    other = {language: f"Other::{deck}" for language, deck in DECKS.items()}
    client.names += ["Other::🇨🇳", *other.values()]
    with pytest.raises(ValueError, match="one 🇨🇳 parent deck"):
        discover_decks(client)
    assert discover_decks(client, {"mandarin": other["mandarin"]}) == other
    assert discover_decks(client, DECKS) == DECKS


def test_missing_language_subdeck_does_not_fall_back_to_old_root():
    client = SyncAnki()
    client.names.remove(DECKS["english"])
    client.names.append("🇦🇺")
    with pytest.raises(ValueError, match="one 🇦🇺"):
        discover_decks(client)


def test_live_load_reads_each_language_subdeck_once_and_ignores_old_roots(
    tmp_path, monkeypatch
):
    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    client = SyncAnki()
    client.names += ["🇦🇺", "🇮🇩"]
    # Anki searches include descendants, so reading the parent would read all
    # three languages. Old roots are empty and must not replace the translations.
    client.deck_ids[deck_query("🇨🇳")] = [1, 2, 3]
    client.deck_ids[deck_query("🇦🇺")] = []
    client.deck_ids[deck_query("🇮🇩")] = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    result = CliRunner().invoke(app, ["load"])
    assert result.exit_code == 0, result.output
    assert "mandarin=1 english=1 indonesian=1" in result.output
    assert client.writes == []


def test_default_load_uses_live_anki_and_writes_bronze(tmp_path, monkeypatch):
    import json

    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    client = SyncAnki()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    result = CliRunner().invoke(app, ["load"])
    assert result.exit_code == 0, result.output
    snapshot = json.loads((tmp_path / "data/bronze/anki/live.json").read_text())
    assert len(snapshot) == 3
    assert {n["note_type"] for n in snapshot} == {"中文", "Lang"}
    assert client.writes == []


def test_sync_cli_runs_quality_check_and_refreshes_final_bronze(
    tmp_path, monkeypatch, project
):
    import json
    from types import SimpleNamespace

    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    client = SyncAnki()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    monkeypatch.setattr("anki_warehouse.sync.PinyinConverter", Converter)

    def audit(database, project, output, decks, **kwargs):
        client.notes[1]["tags"].append(ISSUE_PREFIX + "test")
        return SimpleNamespace(success=True, issue_count=0)

    monkeypatch.setattr("anki_warehouse.quality.run_quality_check", audit)
    result = CliRunner().invoke(app, ["sync", "--project-dir", str(project)])
    assert result.exit_code == 0, result.output
    snapshot = json.loads((tmp_path / "data/bronze/anki/live.json").read_text())
    assert ISSUE_PREFIX + "test" in snapshot[0]["tags"]


def test_sync_with_real_pinyin_passes_dbt_audit(tmp_path, project):
    from anki_warehouse.quality import run_quality_check

    from anki_insights.pinyin import PinyinConverter

    pytest.importorskip("pypinyin_dict")
    client = SyncAnki()
    drop_language(client, "english")
    drop_language(client, "indonesian")
    database = tmp_path / "anki.duckdb"
    result = run_sync(
        client,
        database,
        bronze_dir=tmp_path / "bronze",
        backup_dir=tmp_path / "backups",
        converter=PinyinConverter(),
    )
    assert result.created == 2
    assert client.notes[1]["fields"]["Pinyin"]["value"] == "ni2 hao3"
    assert run_quality_check(
        database, project, tmp_path / "gold", DECKS, client=client
    ).success


def test_generated_pinyin_is_escaped_for_anki_html_fields():
    client = SyncAnki()

    class LiteralConverter:
        def convert(self, text):
            return "ni2 hao3 < &"

    plan = build_plan(
        fetch_live_notes(client, DECKS), DECKS, model_fields(client), LiteralConverter()
    )
    assert plan.updates[0].fields == {"Pinyin": "ni2 hao3 &lt; &amp;"}


def test_sequence_migrates_both_models_only_after_dry_run_and_validation(tmp_path):
    import json

    client = SyncAnki(sequence=False)
    before = deepcopy(client.models)
    preview = sync(client, tmp_path, dry_run=True)
    assert preview.updated == 3
    assert client.models == before and client.writes == []
    plan = json.loads((preview.run_dir / "plan.json").read_text())
    assert set(plan["add_sequence_field"]) == {"中文", "Lang"}
    result = sync(client, tmp_path)
    assert result.updated == 3
    assert all(names[-1] == "Sequence" for names in client.models.values())
    assert {n["fields"]["Sequence"]["value"] for n in client.notes.values()} == {
        "000001"
    }
    client.writes.clear()
    assert sync(client, tmp_path).updated == 0
    assert client.writes == []


def test_sequence_uses_mandarin_creation_order_and_closes_gaps_after_deletion(tmp_path):
    from anki_warehouse.bronze import FIELDS

    client = SyncAnki()
    client.notes.clear()
    for ids in client.deck_ids.values():
        ids.clear()
    for parent_id, hanzi in [(300, "再见"), (100, "你好"), (200, "谢谢")]:
        for language in DECKS:
            note_id = (
                parent_id
                if language == "mandarin"
                else (1000 if language == "english" else 2000) - parent_id
            )
            model = "中文" if language == "mandarin" else "Lang"
            values = {
                "front": hanzi if language == "mandarin" else "same translation",
                "pinyin": "old",
                "back": "same translation",
                "english": "same translation",
                "hanzi": hanzi,
                "sequence": "999999",
            }
            client.notes[note_id] = {
                "noteId": note_id,
                "modelName": model,
                "tags": [],
                "fields": {
                    name.title(): {"value": values[name]}
                    for name in (*FIELDS[language], "sequence")
                },
            }
            client.deck_ids[deck_query(DECKS[language])].append(note_id)
    sync(client, tmp_path)
    for note in fetch_live_notes(client, DECKS):
        assert (
            note.sequence
            == {"你好": "000001", "谢谢": "000002", "再见": "000003"}[note.hanzi]
        )
    del client.notes[100]
    client.deck_ids[deck_query(DECKS["mandarin"])].remove(100)
    sync(client, tmp_path)
    for note in fetch_live_notes(client, DECKS):
        assert (
            note.sequence
            == {"你好": "", "谢谢": "000001", "再见": "000002"}[note.hanzi]
        )
    client.writes.clear()
    assert sync(client, tmp_path).updated == 0
    assert client.writes == []


def test_missing_translation_inherits_sequence_and_does_not_affect_order(tmp_path):
    client = SyncAnki()
    drop_language(client, "english")
    assert sync(client, tmp_path).created == 1
    notes = fetch_live_notes(client, DECKS)
    assert {note.sequence for note in notes} == {"000001"}


def test_partial_schema_migration_can_be_retried_without_readding_fields(
    tmp_path, monkeypatch
):
    client = SyncAnki(sequence=False)
    add = client.add_model_field
    failed = False

    def add_then_timeout(model, field):
        nonlocal failed
        add(model, field)
        if not failed:
            failed = True
            raise AnkiClientError("Timeout after field was added")

    monkeypatch.setattr(client, "add_model_field", add_then_timeout)
    with pytest.raises(AnkiClientError, match="Timeout"):
        sync(client, tmp_path)
    assert sync(client, tmp_path).updated == 3
    assert all(names.count("Sequence") == 1 for names in client.models.values())
    assert {n.sequence for n in fetch_live_notes(client, DECKS)} == {"000001"}


def test_bad_anchors_never_trigger_schema_migration(tmp_path):
    client = SyncAnki(sequence=False)
    client.notes[1]["fields"]["Back"]["value"] = ""
    with pytest.raises(ValueError, match="must be filled"):
        sync(client, tmp_path)
    assert client.writes == [("tags_add", [1], ISSUE_PREFIX + "missing_back")]
    assert all("Sequence" not in fields for fields in client.models.values())


def test_flagged_exports_preserve_sequence_in_optional_column(tmp_path):
    from anki_warehouse.bronze import DeckExport, read_export
    from anki_warehouse.quality import _write_flagged_exports

    notes = fetch_live_notes(SyncAnki(), DECKS)
    _write_flagged_exports(notes, {}, tmp_path)
    for language, deck in DECKS.items():
        exported = read_export(
            DeckExport(language, tmp_path / "flagged_decks" / f"{language}.txt", deck)
        )
        assert exported[0].sequence == "000001"
        original = next(note for note in notes if note.language == language)
        assert (exported[0].front, exported[0].back, exported[0].tags) == (
            original.front,
            original.back,
            original.tags,
        )


def test_dbt_exposes_sequence_and_detects_cross_language_mismatch(tmp_path, project):
    import duckdb
    from anki_warehouse.bronze import replace_bronze

    from .conftest import dbt

    client = SyncAnki()
    client.notes[2]["fields"]["Sequence"]["value"] = "000002"
    database = tmp_path / "anki.duckdb"
    replace_bronze(fetch_live_notes(client, DECKS), database)
    result = dbt(project, database, "run")
    assert result.returncode == 0, result.stdout + result.stderr
    result = dbt(project, database, "test", "--select", "sequence_matches")
    assert result.returncode == 1, result.stdout + result.stderr
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.sql(
            "select sequence, sequence_number from gold.phrase_translations"
        ).fetchall() == [("000001", 1)]
        assert connection.sql(
            "select count(*) from gold.quality_issues where issue_code='sequence_mismatch'"
        ).fetchone() == (3,)
        assert connection.sql(
            "select count(*) from gold.validated_translations"
        ).fetchone() == (0,)


def incomplete_duplicate():
    client = SyncAnki()
    client.notes[1]["fields"]["Front"]["value"] = "我喜欢妈妈"
    for note_id in (2, 3):
        client.notes[note_id]["fields"]["Hanzi"]["value"] = "我喜欢妈妈"
    client.notes[4] = deepcopy(client.notes[1])
    client.notes[4]["noteId"] = 4
    client.notes[4]["tags"] = ["custom"]
    for field, value in {
        "Front": "我妈妈",
        "Pinyin": "",
        "Back": "",
        "English": "",
        "Sequence": "",
    }.items():
        client.notes[4]["fields"][field]["value"] = value
    client.deck_ids[deck_query(DECKS["mandarin"])].append(4)
    return client


def test_blocked_note_gets_hanzi_errors_missing_field_tags_and_library_dedup(tmp_path):
    import csv

    from anki_warehouse.preflight import SyncBlocked

    client = incomplete_duplicate()
    original_fields = {
        nid: deepcopy(note["fields"]) for nid, note in client.notes.items()
    }
    with pytest.raises(SyncBlocked) as error:
        sync(client, tmp_path)
    message = str(error.value)
    assert "Hanzi '我妈妈'" in message
    assert "missing Back (Indonesian)" in message
    assert "missing English" in message
    assert "missing Front" not in message
    assert "vocabulary duplicate (token_duplicate)" in message
    assert "Issue and duplicate tags refreshed" in message
    assert set(client.notes[4]["tags"]) == {
        "custom",
        "token_duplicate",
        ISSUE_PREFIX + "missing_back",
        ISSUE_PREFIX + "missing_english_field",
        ISSUE_PREFIX + "missing_pinyin",
    }
    assert {
        nid: note["fields"] for nid, note in client.notes.items()
    } == original_fields
    assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)
    report = next((tmp_path / "backups").glob("*/dedup.csv"))
    with report.open() as handle:
        rows = list(csv.DictReader(handle))
    assert rows[-1]["text"] == "我妈妈"
    assert rows[-1]["status"] == "DUPLICATE"


def test_issue_flags_clear_as_fields_are_fixed_and_dedup_is_inherited_then_recomputed(
    tmp_path,
):
    from anki_warehouse.preflight import SyncBlocked

    client = incomplete_duplicate()
    with pytest.raises(SyncBlocked):
        sync(client, tmp_path)
    client.notes[4]["fields"]["Back"]["value"] = "Ibuku"
    with pytest.raises(SyncBlocked, match="missing English"):
        sync(client, tmp_path)
    assert ISSUE_PREFIX + "missing_back" not in client.notes[4]["tags"]
    assert ISSUE_PREFIX + "missing_english_field" in client.notes[4]["tags"]
    client.writes.clear()
    with pytest.raises(SyncBlocked):
        sync(client, tmp_path)
    assert client.writes == []
    client.notes[4]["fields"]["English"]["value"] = "My mother"
    result = sync(client, tmp_path)
    assert result.created == 2 and result.duplicates == 1
    children = [
        note for note in fetch_live_notes(client, DECKS) if note.hanzi == "我妈妈"
    ]
    assert len(children) == 3
    assert all(
        set(note.tags.split()) == {"custom", "token_duplicate"} for note in children
    )
    # Removing the earlier vocabulary source makes this note add new words again.
    for language, note_id in [("mandarin", 1), ("english", 2), ("indonesian", 3)]:
        del client.notes[note_id]
        client.deck_ids[deck_query(DECKS[language])].remove(note_id)
    assert sync(client, tmp_path).duplicates == 0
    assert all("token_duplicate" not in note["tags"] for note in client.notes.values())


def test_blocked_dry_run_only_saves_diagnostic_plan(tmp_path):
    import json

    from anki_warehouse.preflight import SyncBlocked

    client = incomplete_duplicate()
    before = deepcopy(client.notes)
    with pytest.raises(SyncBlocked, match="Dry run"):
        sync(client, tmp_path, dry_run=True)
    assert client.notes == before and client.writes == []
    plan = json.loads(next((tmp_path / "backups").glob("*/plan.json")).read_text())
    assert plan["blocked"] and plan["vocabulary_duplicates"] == 1
    assert plan["additions"] == plan["add_sequence_field"] == []
    assert all(not update["fields"] for update in plan["updates"])


def test_pinyin_failure_identifies_hanzi_and_tags_the_note_until_success(tmp_path):
    from anki_warehouse.preflight import SyncBlocked

    class BrokenConverter:
        def convert(self, front):
            raise ValueError("unsupported pronunciation")

    client = SyncAnki()
    with pytest.raises(SyncBlocked, match="Hanzi '你好'.*cannot generate Pinyin"):
        run_sync(
            client,
            tmp_path / "anki.duckdb",
            bronze_dir=tmp_path / "bronze",
            backup_dir=tmp_path / "backups",
            converter=BrokenConverter(),
        )
    assert ISSUE_PREFIX + "pinyin_error" in client.notes[1]["tags"]
    assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)
    sync(client, tmp_path)
    assert ISSUE_PREFIX + "pinyin_error" not in client.notes[1]["tags"]


def test_all_mandarin_conversion_failures_get_tags_in_one_pass(tmp_path):
    from anki_warehouse.preflight import SyncBlocked

    client = SyncAnki()
    client.notes[4] = deepcopy(client.notes[1])
    client.notes[4]["noteId"] = 4
    client.notes[4]["fields"]["Front"]["value"] = "再见"
    client.deck_ids[deck_query(DECKS["mandarin"])].append(4)

    class BrokenConverter:
        def convert(self, front):
            raise ValueError("no reading")

    with pytest.raises(SyncBlocked) as error:
        run_sync(
            client,
            tmp_path / "anki.duckdb",
            bronze_dir=tmp_path / "bronze",
            backup_dir=tmp_path / "backups",
            converter=BrokenConverter(),
        )
    assert "Hanzi '你好'" in str(error.value) and "Hanzi '再见'" in str(error.value)
    assert all(
        ISSUE_PREFIX + "pinyin_error" in client.notes[nid]["tags"] for nid in (1, 4)
    )
    assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)


def test_no_mandarin_anchors_tags_surviving_translations(tmp_path):
    from anki_warehouse.preflight import SyncBlocked

    client = SyncAnki()
    drop_language(client, "mandarin")
    with pytest.raises(SyncBlocked, match="No Mandarin anchors"):
        sync(client, tmp_path)
    assert all(
        ISSUE_PREFIX + "missing_mandarin" in note["tags"]
        for note in client.notes.values()
    )
    assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)


@pytest.mark.parametrize("note_id", [1, 2, 3])
def test_real_wrong_note_type_is_tagged_without_reinterpreting_its_fields(
    tmp_path, note_id
):
    from anki_warehouse.preflight import SyncBlocked

    client = SyncAnki()
    source = client.notes[2 if note_id == 1 else 1]
    client.notes[note_id]["modelName"] = source["modelName"]
    client.notes[note_id]["fields"] = deepcopy(source["fields"])
    original = {nid: deepcopy(note["fields"]) for nid, note in client.notes.items()}
    with pytest.raises(SyncBlocked, match="Hanzi '你好'.*use note type"):
        sync(client, tmp_path)
    assert ISSUE_PREFIX + "wrong_note_type" in client.notes[note_id]["tags"]
    assert {nid: note["fields"] for nid, note in client.notes.items()} == original
    assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)


@pytest.mark.parametrize("problem", ["duplicate_ids", "missing_field", "invalid_value"])
def test_malformed_live_data_aborts_before_writes(tmp_path, problem):
    client = SyncAnki()
    if problem == "duplicate_ids":
        client.deck_ids[deck_query(DECKS["mandarin"])].append(1)
    elif problem == "missing_field":
        del client.notes[1]["fields"]["Back"]
    else:
        client.notes[1]["fields"]["Back"] = {"value": None}
    with pytest.raises(ValueError):
        sync(client, tmp_path)
    assert client.writes == []


def test_identical_tag_changes_are_batched_across_notes(tmp_path):
    client = SyncAnki()
    for note_id in (2, 3):
        client.notes[note_id]["tags"] = ["old"]
    result = sync(client, tmp_path)
    assert result.updated == 2
    tag_writes = [write for write in client.writes if write[0].startswith("tags_")]
    assert len(tag_writes) == 2
    assert all(set(write[1]) == {2, 3} for write in tag_writes)
    assert all(set(note["tags"]) == {"💎", "🦈"} for note in client.notes.values())


def test_sync_rejects_missing_audit_project_before_connecting_to_anki(
    tmp_path, monkeypatch
):
    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "anki_warehouse.cli.AnkiClient",
        lambda *args: pytest.fail("Missing audit setup must fail before Anki access"),
    )
    result = CliRunner().invoke(app, ["sync"])
    assert isinstance(result.exception, ValueError)
    assert "No dbt project" in str(result.exception)


@pytest.mark.parametrize(
    "problem",
    [
        "report_database_collision",
        "database_is_output",
        "database_under_report",
        "missing_profiles",
    ],
)
def test_sync_rejects_invalid_audit_setup_before_anki_access(
    tmp_path, monkeypatch, project, problem
):
    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "anki_warehouse.cli.AnkiClient",
        lambda *args: pytest.fail(
            "Invalid output configuration must fail before Anki access"
        ),
    )
    arguments = ["sync", "--project-dir", str(project)]
    if problem != "missing_profiles":
        arguments += [
            "--database",
            {
                "report_database_collision": "data/gold/quality_issues.csv",
                "database_is_output": "data/gold",
                "database_under_report": "data/gold/quality_issues.csv/anki.duckdb",
            }[problem],
        ]
        expected = "must not overwrite"
    else:
        (project / "profiles.yml").unlink()
        expected = "profiles.yml"
    result = CliRunner().invoke(app, arguments)
    assert isinstance(result.exception, ValueError)
    assert expected in str(result.exception)


def test_creation_batches_preserve_receipts_and_rerun_without_duplicates(
    tmp_path, monkeypatch
):
    import json

    client = SyncAnki()
    client.batch_size = 3
    drop_language(client, "english")
    drop_language(client, "indonesian")
    for nid, hanzi in [(4, "再见"), (5, "谢谢")]:
        client.notes[nid] = deepcopy(client.notes[1])
        client.notes[nid]["noteId"] = nid
        client.notes[nid]["fields"]["Front"]["value"] = hanzi
        client.deck_ids[deck_query(DECKS["mandarin"])].append(nid)
    add = client.add_notes
    requests = []

    def record_batch(notes):
        requests.append(len(notes))
        return add(notes)

    monkeypatch.setattr(client, "add_notes", record_batch)
    result = sync(client, tmp_path)
    assert result.created == 6
    assert requests == [3, 3]
    receipts = json.loads((result.run_dir / "created.json").read_text())
    assert len(receipts) == len(set(receipts)) == 6
    assert all(nid in client.notes for nid in receipts)
    requests.clear()
    assert sync(client, tmp_path).created == 0
    assert requests == []


@pytest.mark.parametrize("refused_index", [0, 1])
def test_partly_refused_batch_journals_successes_and_reruns_safely(
    tmp_path, monkeypatch, refused_index
):
    import json

    client = SyncAnki()
    drop_language(client, "english")
    drop_language(client, "indonesian")
    add = client.add_notes
    first = True

    def partial_refusal(notes):
        nonlocal first
        if not first:
            return add(notes)
        first = False
        return [
            None if index == refused_index else add([note])[0]
            for index, note in enumerate(notes)
        ]

    monkeypatch.setattr(client, "add_notes", partial_refusal)
    with pytest.raises(AnkiClientError, match="refused"):
        sync(client, tmp_path)
    run = next((tmp_path / "backups").iterdir())
    receipts = json.loads((run / "created.json").read_text())
    assert receipts == [next(nid for nid in client.notes if nid != 1)]
    assert json.loads((run / "error.json").read_text())["created_ids"] == receipts
    assert sync(client, tmp_path).created == 1
    assert len(client.notes) == 3
