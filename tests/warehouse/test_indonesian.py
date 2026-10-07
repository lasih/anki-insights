"""Exercise the Indonesian parent/inverse workflow against stateful Anki."""

import json
from copy import deepcopy

import pytest
from anki_warehouse.indonesian import (
    ISSUE_PREFIX,
    LEGACY_SOURCE_TAG_PREFIX,
    MODEL,
    SOURCE_DECK,
    TARGET_DECK,
    run_indonesian_sync,
)

from anki_insights.anki import AnkiClient, AnkiClientError, deck_query


class IndonesianAnki(AnkiClient):
    """Include descendants in searches, as Anki does, and retain every write."""

    def __init__(self):
        super().__init__(batch_size=2)
        self.names = [SOURCE_DECK, TARGET_DECK]
        self.models = {MODEL: ["Front", "Back", "Sequence"]}
        self.notes = {}
        self.decks = {}
        self.writes = []
        self.queries = []
        self.query_reads = {}
        self.before_second_query = None
        self.reads = {}
        self.before_second_read = None
        self.put(100, "halo", "hello")
        self.put(200, "terima kasih", "thank you")

    def put(
        self,
        note_id,
        front,
        back,
        *,
        deck=SOURCE_DECK,
        model=MODEL,
        sequence="",
        tags=None,
    ):
        self.notes[note_id] = {
            "noteId": note_id,
            "modelName": model,
            "fields": {
                "Front": {"value": front},
                "Back": {"value": back},
                "Sequence": {"value": sequence},
            },
            "tags": list(tags or []),
        }
        self.decks[note_id] = deck
        if deck not in self.names:
            self.names.append(deck)

    def delete(self, note_id):
        del self.notes[note_id]
        del self.decks[note_id]

    def _invoke(self, action, **params):
        raise AssertionError(f"Unexpected live Anki call: {action}")

    def find_notes(self, query):
        self.queries.append(query)
        self.query_reads[query] = self.query_reads.get(query, 0) + 1
        if self.query_reads[query] == 2 and self.before_second_query is not None:
            callback, self.before_second_query = self.before_second_query, None
            callback()
        excluded = [name for name in self.names if "-" + deck_query(name) in query]
        included = [
            name
            for name in self.names
            if deck_query(name) in query and name not in excluded
        ]
        assert len(included) == 1, query
        root = included[0]
        return [
            note_id
            for note_id, deck in self.decks.items()
            if (deck == root or deck.startswith(root + "::"))
            and not any(
                deck == name or deck.startswith(name + "::") for name in excluded
            )
        ]

    def get_notes(self, note_ids):
        key = tuple(note_ids)
        self.reads[key] = self.reads.get(key, 0) + 1
        if self.reads[key] == 2 and self.before_second_read is not None:
            callback, self.before_second_read = self.before_second_read, None
            callback()
        return deepcopy([self.notes[note_id] for note_id in note_ids])

    def deck_names(self):
        return self.names.copy()

    def model_field_names(self, model):
        return self.models[model].copy()

    def create_deck(self, name):
        self.writes.append(("deck", name))
        if name not in self.names:
            self.names.append(name)

    def update_note_fields(self, note_id, fields):
        self.writes.append(("fields", note_id, deepcopy(fields)))
        for name, value in fields.items():
            assert name in self.notes[note_id]["fields"]
            self.notes[note_id]["fields"][name]["value"] = value

    def add_tags(self, note_ids, tags):
        self.writes.append(("tags_add", note_ids.copy(), tags))
        for note_id in note_ids:
            self.notes[note_id]["tags"] = sorted(
                set(self.notes[note_id]["tags"]) | set(tags.split())
            )

    def remove_tags(self, note_ids, tags):
        self.writes.append(("tags_remove", note_ids.copy(), tags))
        for note_id in note_ids:
            self.notes[note_id]["tags"] = sorted(
                set(self.notes[note_id]["tags"]) - set(tags.split())
            )

    def add_notes(self, additions):
        result = []
        for addition in additions:
            assert addition["modelName"] == MODEL
            assert addition["deckName"] in self.names
            note_id = max(self.notes, default=1000) + 1
            self.writes.append(("create", note_id, deepcopy(addition)))
            self.notes[note_id] = {
                "noteId": note_id,
                "modelName": addition["modelName"],
                "fields": {
                    name: {"value": value} for name, value in addition["fields"].items()
                },
                "tags": addition["tags"].copy(),
            }
            self.decks[note_id] = addition["deckName"]
            result.append(note_id)
        return result


def sync(client, tmp_path, **kwargs):
    return run_indonesian_sync(client, backup_dir=tmp_path / "backups", **kwargs)


def value(client, note_id, field):
    return client.notes[note_id]["fields"][field]["value"]


def inverse_ids(client):
    return [
        note_id
        for note_id, deck in client.decks.items()
        if deck == TARGET_DECK or deck.startswith(TARGET_DECK + "::")
    ]


def inverse_for(client, source_id):
    sequence = value(client, source_id, "Sequence")
    assert sequence
    matches = [
        note_id
        for note_id in inverse_ids(client)
        if value(client, note_id, "Sequence") == sequence
    ]
    assert len(matches) == 1
    return matches[0]


def test_generates_ordered_sequences_then_inverses_and_reruns_without_writes(tmp_path):
    client = IndonesianAnki()
    result = sync(client, tmp_path)
    assert (result.sources, result.created, result.duplicates) == (2, 2, 0)
    assert result.run_dir.name.startswith("indonesian_sync_")
    assert (result.run_dir / "before.json").is_file()
    assert (result.run_dir / "plan.json").is_file()
    assert (result.run_dir / "dedup.csv").is_file()
    assert (result.run_dir / "after.json").is_file()
    for source_id, sequence in [(100, "000001"), (200, "000002")]:
        target_id = inverse_for(client, source_id)
        assert value(client, source_id, "Sequence") == sequence
        assert value(client, target_id, "Sequence") == sequence
        assert value(client, target_id, "Front") == value(client, source_id, "Back")
        assert value(client, target_id, "Back") == value(client, source_id, "Front")
    client.writes.clear()
    rerun = sync(client, tmp_path)
    assert rerun.created == rerun.updated == 0
    assert client.writes == []


def test_exact_parent_excludes_english_and_every_other_child(tmp_path):
    client = IndonesianAnki()
    client.put(300, "existing inverse", "halo", deck=TARGET_DECK)
    client.put(400, "child source", "", deck=SOURCE_DECK + "::Phrases")
    client.put(500, "nested child", "", deck=SOURCE_DECK + "::Phrases::Old")
    ignored = deepcopy({note_id: client.notes[note_id] for note_id in [400, 500]})
    result = sync(client, tmp_path)
    assert result.sources == 2
    assert {note_id: client.notes[note_id] for note_id in [400, 500]} == ignored
    source_queries = [
        query
        for query in client.queries
        if query.startswith(deck_query(SOURCE_DECK) + " ")
    ]
    assert source_queries
    assert all("-" + deck_query(TARGET_DECK) in query for query in source_queries)
    assert all(
        "-" + deck_query(SOURCE_DECK + "::Phrases") in query for query in source_queries
    )


def test_token_duplicates_are_mirrored_and_tags_clear_after_new_vocabulary(tmp_path):
    client = IndonesianAnki()
    client.put(300, "halo terima kasih", "hello and thank you")
    result = sync(client, tmp_path)
    assert result.duplicates == 1 and result.created == 3
    target_id = inverse_for(client, 300)
    assert "token_duplicate" in client.notes[300]["tags"]
    assert "token_duplicate" in client.notes[target_id]["tags"]
    client.notes[300]["fields"]["Front"]["value"] = "selamat pagi"
    client.notes[target_id]["tags"].append("my_english_tag")
    result = sync(client, tmp_path)
    assert result.created == result.duplicates == 0
    assert inverse_for(client, 300) == target_id
    assert "token_duplicate" not in client.notes[300]["tags"]
    assert "token_duplicate" not in client.notes[target_id]["tags"]
    assert "my_english_tag" in client.notes[target_id]["tags"]


def test_source_edits_and_sequence_reuse_keep_the_same_inverse_identity(tmp_path):
    client = IndonesianAnki()
    sync(client, tmp_path)
    deleted_target = inverse_for(client, 100)
    surviving_target = inverse_for(client, 200)
    client.notes[200]["fields"]["Front"]["value"] = "selamat malam"
    client.notes[200]["fields"]["Back"]["value"] = "good evening"
    assert sync(client, tmp_path).created == 0
    assert inverse_for(client, 200) == surviving_target
    assert value(client, surviving_target, "Front") == "good evening"
    assert value(client, surviving_target, "Back") == "selamat malam"
    orphan_before = deepcopy(client.notes[deleted_target])
    client.delete(100)
    result = sync(client, tmp_path)
    assert result.created == 0 and result.orphans == 1
    assert value(client, 200, "Sequence") == "000001"
    assert value(client, surviving_target, "Sequence") == "000001"
    assert value(client, deleted_target, "Sequence") == ""
    assert (
        value(client, deleted_target, "Front")
        == orphan_before["fields"]["Front"]["value"]
    )
    assert (
        value(client, deleted_target, "Back")
        == orphan_before["fields"]["Back"]["value"]
    )
    assert ISSUE_PREFIX + "missing_source" in client.notes[deleted_target]["tags"]
    client.writes.clear()
    assert sync(client, tmp_path).updated == 0
    assert client.writes == []


def test_existing_inverse_is_adopted_ignoring_stale_sequence_and_preserving_user_tags(
    tmp_path,
):
    client = IndonesianAnki()
    client.put(
        300, "<b>hello</b>", " halo\u00a0 ", deck=TARGET_DECK, tags=["review_me"]
    )
    result = sync(client, tmp_path)
    assert result.matched == 1 and result.created == 1
    assert inverse_for(client, 100) == 300
    assert value(client, 300, "Sequence") == "000001"
    assert "review_me" in client.notes[300]["tags"]
    client.notes[100]["fields"]["Front"]["value"] = "hai"
    client.notes[100]["fields"]["Back"]["value"] = "hi"
    assert sync(client, tmp_path).created == 0
    assert inverse_for(client, 100) == 300
    assert value(client, 300, "Front") == "hi"
    assert value(client, 300, "Back") == "hai"


def test_shared_english_translation_does_not_merge_different_indonesian_sources(
    tmp_path,
):
    client = IndonesianAnki()
    client.notes[200]["fields"]["Back"]["value"] = "hello"
    result = sync(client, tmp_path)
    assert result.created == 2
    assert inverse_for(client, 100) != inverse_for(client, 200)
    assert {value(client, note_id, "Front") for note_id in inverse_ids(client)} == {
        "hello"
    }
    assert {value(client, note_id, "Back") for note_id in inverse_ids(client)} == {
        "halo",
        "terima kasih",
    }
    assert all(
        write[2]["options"]["allowDuplicate"]
        for write in client.writes
        if write[0] == "create"
    )


@pytest.mark.parametrize("field", ["Front", "Back"])
@pytest.mark.parametrize(
    "blank",
    [
        "",
        " \t ",
        "<br>",
        "<div>&nbsp;</div>",
        "[sound:only.mp3]",
        "\u200b",
        "\u0301",
        "\ufe0f",
    ],
)
def test_missing_readable_source_fields_are_tagged_while_valid_sources_sync(
    tmp_path, field, blank
):
    client = IndonesianAnki()
    client.notes[100]["fields"][field]["value"] = blank
    result = sync(client, tmp_path)
    assert (result.sources, result.created, result.skipped) == (2, 1, 1)
    assert result.issues >= 1 and result.flagged >= 1
    assert ISSUE_PREFIX + "missing_" + field.lower() in client.notes[100]["tags"]
    assert value(client, 100, field) == blank
    assert value(client, 100, "Sequence") == "000001"
    assert value(client, 200, "Sequence") == "000002"
    assert not any(
        LEGACY_SOURCE_TAG_PREFIX + "100" in client.notes[note_id]["tags"]
        for note_id in inverse_ids(client)
    )
    assert value(client, inverse_for(client, 200), "Front") == "thank you"
    plans = list((tmp_path / "backups").glob("indonesian_sync_*/plan.json"))
    assert len(plans) == 1
    assert (result.run_dir / "after.json").is_file()


@pytest.mark.parametrize(
    "problem", ["wrong_model", "missing_sequence", "extra_field", "case_collision"]
)
def test_schema_or_note_type_issues_are_tagged_and_unsafe_fields_are_skipped(
    tmp_path, problem
):
    client = IndonesianAnki()
    if problem == "wrong_model":
        client.notes[100]["modelName"] = "Lang"
    elif problem == "missing_sequence":
        client.models[MODEL].remove("Sequence")
        for note in client.notes.values():
            del note["fields"]["Sequence"]
    elif problem == "extra_field":
        client.models[MODEL].append("Hanzi")
    else:
        client.models[MODEL].append("front")
    result = sync(client, tmp_path)
    assert result.issues and result.skipped
    if problem == "wrong_model":
        assert ISSUE_PREFIX + "wrong_note_type" in client.notes[100]["tags"]
        assert result.created == 1
        assert value(client, 100, "Sequence") == ""
        assert value(client, inverse_for(client, 200), "Front") == "thank you"
        assert not any(
            write[0] == "fields" and write[1] == 100 for write in client.writes
        )
    else:
        assert result.created == 0
        assert all(
            ISSUE_PREFIX + "wrong_schema" in note["tags"]
            for note in client.notes.values()
        )
        assert all(write[0] in {"tags_add", "tags_remove"} for write in client.writes)


def test_bad_basic_note_is_visibly_tagged_and_repair_clears_flags_and_resumes_sync(
    tmp_path,
):
    client = IndonesianAnki()
    client.notes[100]["modelName"] = "Basic"
    client.notes[100]["fields"]["Back"]["value"] = ""
    del client.notes[100]["fields"]["Sequence"]
    client.notes[100]["tags"] = [
        "personal",
        ISSUE_PREFIX + "future_issue",
        ISSUE_PREFIX + "missing_front",
    ]
    result = sync(client, tmp_path)
    assert (
        result.sources,
        result.created,
        result.skipped,
        result.issues,
        result.flagged,
    ) == (2, 1, 1, 2, 1)
    assert {ISSUE_PREFIX + "wrong_note_type", ISSUE_PREFIX + "missing_back"}.issubset(
        client.notes[100]["tags"]
    )
    assert ISSUE_PREFIX + "missing_front" not in client.notes[100]["tags"]
    assert "Sequence" not in client.notes[100]["fields"]
    assert not any(write[0] == "fields" and write[1] == 100 for write in client.writes)
    existing_target = inverse_for(client, 200)
    assert value(client, existing_target, "Front") == "thank you"
    client.notes[100]["modelName"] = MODEL
    client.notes[100]["fields"]["Back"]["value"] = "hello"
    client.notes[100]["fields"]["Sequence"] = {"value": ""}
    result = sync(client, tmp_path)
    assert (result.created, result.skipped, result.issues, result.flagged) == (
        1,
        0,
        0,
        0,
    )
    assert inverse_for(client, 200) == existing_target
    assert value(client, inverse_for(client, 100), "Front") == "hello"
    assert value(client, 100, "Sequence") == "000001"
    assert value(client, 200, "Sequence") == "000002"
    assert set(client.notes[100]["tags"]) == {"personal", ISSUE_PREFIX + "future_issue"}


def test_existing_inverse_of_invalid_source_keeps_content_and_recovers_after_repair(
    tmp_path,
):
    client = IndonesianAnki()
    sync(client, tmp_path)
    target_id = inverse_for(client, 100)
    target_fields = deepcopy(client.notes[target_id]["fields"])
    client.notes[100]["fields"]["Back"]["value"] = "<br>"
    client.notes[200]["fields"]["Back"]["value"] = "thanks"
    result = sync(client, tmp_path)
    assert result.created == 0 and result.skipped == 1
    assert ISSUE_PREFIX + "missing_back" in client.notes[100]["tags"]
    assert ISSUE_PREFIX + "invalid_source" in client.notes[target_id]["tags"]
    assert ISSUE_PREFIX + "missing_source" not in client.notes[target_id]["tags"]
    assert client.notes[target_id]["fields"] == target_fields
    assert value(client, inverse_for(client, 200), "Front") == "thanks"
    client.notes[100]["fields"]["Back"]["value"] = "hi"
    result = sync(client, tmp_path)
    assert result.created == result.skipped == result.issues == 0
    assert inverse_for(client, 100) == target_id
    assert value(client, target_id, "Front") == "hi"
    assert ISSUE_PREFIX + "invalid_source" not in client.notes[target_id]["tags"]
    assert ISSUE_PREFIX + "missing_back" not in client.notes[100]["tags"]


def test_wrong_type_inverse_reserves_matching_source_and_prevents_duplicate_creation(
    tmp_path,
):
    client = IndonesianAnki()
    client.put(300, "hello", "halo", deck=TARGET_DECK, model="Basic")
    result = sync(client, tmp_path)
    assert result.created == 1 and result.skipped == 1
    assert ISSUE_PREFIX + "wrong_note_type" in client.notes[300]["tags"]
    assert ISSUE_PREFIX + "invalid_counterpart" in client.notes[100]["tags"]
    assert value(client, 300, "Front") == "hello"
    assert value(client, 300, "Back") == "halo"
    assert not any(write[0] == "fields" and write[1] == 300 for write in client.writes)
    assert value(client, inverse_for(client, 200), "Front") == "thank you"


def test_quality_dry_run_previews_tags_and_valid_additions_without_mutations(tmp_path):
    client = IndonesianAnki()
    client.notes[100]["fields"]["Back"]["value"] = "<br>"
    before = deepcopy(client.notes)
    result = sync(client, tmp_path, dry_run=True)
    assert result.dry_run
    assert (result.created, result.skipped, result.issues, result.flagged) == (
        1,
        1,
        1,
        1,
    )
    plan = json.loads((result.run_dir / "plan.json").read_text())
    assert ISSUE_PREFIX + "missing_back" in json.dumps(plan)
    assert client.notes == before and client.writes == []


@pytest.mark.parametrize(
    "problem", ["invalid_tags", "invalid_fields", "invalid_field_value"]
)
def test_malformed_anki_responses_still_fail_before_any_mutation(tmp_path, problem):
    client = IndonesianAnki()
    if problem == "invalid_tags":
        client.notes[100]["tags"] = None
    elif problem == "invalid_fields":
        client.notes[100]["fields"] = None
    else:
        client.notes[100]["fields"]["Back"]["value"] = 123
    with pytest.raises(ValueError):
        sync(client, tmp_path)
    assert client.writes == []


def test_target_descendant_can_be_adopted_without_creating_a_duplicate(tmp_path):
    client = IndonesianAnki()
    client.put(300, "hello", "halo", deck=TARGET_DECK + "::Phrases")
    assert sync(client, tmp_path).created == 1
    assert inverse_for(client, 100) == 300
    assert client.decks[300] == TARGET_DECK + "::Phrases"


def test_dry_run_saves_reviewable_plan_and_does_not_create_missing_deck(tmp_path):
    client = IndonesianAnki()
    client.names.remove(TARGET_DECK)
    before = deepcopy(client.notes)
    result = sync(client, tmp_path, dry_run=True)
    assert result.dry_run and result.created == 2
    assert (result.run_dir / "before.json").is_file()
    assert (result.run_dir / "plan.json").is_file()
    assert client.notes == before and client.writes == []
    assert TARGET_DECK not in client.names
    result = sync(client, tmp_path)
    assert result.created == 2
    assert client.writes[0] == ("deck", TARGET_DECK)


@pytest.mark.parametrize(
    "change",
    ["contents", "membership", "target_contents", "target_membership", "schema"],
)
def test_snapshot_changes_during_planning_are_detected_before_writing(tmp_path, change):
    client = IndonesianAnki()
    if change == "target_contents":
        client.put(
            300,
            "hello",
            "halo",
            deck=TARGET_DECK,
            tags=[LEGACY_SOURCE_TAG_PREFIX + "100"],
        )

    def edit():
        if change == "contents":
            client.notes[100]["fields"]["Back"]["value"] = "changed during planning"
        elif change == "membership":
            client.put(300, "selamat pagi", "good morning")
        elif change == "target_contents":
            client.notes[300]["fields"]["Front"]["value"] = "changed during planning"
        elif change == "target_membership":
            client.put(300, "hello", "halo", deck=TARGET_DECK)
        else:
            client.models[MODEL][0] = "front"
            for note in client.notes.values():
                note["fields"]["front"] = note["fields"].pop("Front")

    if change == "contents":
        client.before_second_read = edit
    else:
        client.before_second_query = edit
    with pytest.raises(ValueError, match="changed"):
        sync(client, tmp_path)
    assert client.writes == []


def test_timeout_after_committed_creation_can_be_safely_rerun(tmp_path, monkeypatch):
    client = IndonesianAnki()
    add = client.add_notes
    failed = False

    def commit_then_timeout(notes):
        nonlocal failed
        if not failed:
            failed = True
            add(notes[:1])
            raise AnkiClientError("Timeout after server committed")
        return add(notes)

    monkeypatch.setattr(client, "add_notes", commit_then_timeout)
    with pytest.raises(AnkiClientError, match="Timeout"):
        sync(client, tmp_path)
    first_target = inverse_for(client, 100)
    assert len(inverse_ids(client)) == 1
    assert sync(client, tmp_path).created == 1
    assert inverse_for(client, 100) == first_target
    assert len(inverse_ids(client)) == 2
    client.writes.clear()
    assert sync(client, tmp_path).created == 0
    assert client.writes == []


def test_partly_refused_addition_is_journaled_and_rerun_creates_only_missing_inverse(
    tmp_path, monkeypatch
):
    client = IndonesianAnki()
    add = client.add_notes
    failed = False

    def partly_refuse(notes):
        nonlocal failed
        if not failed:
            failed = True
            return [*add(notes[:1]), None]
        return add(notes)

    monkeypatch.setattr(client, "add_notes", partly_refuse)
    with pytest.raises(AnkiClientError, match="refused"):
        sync(client, tmp_path)
    journals = list((tmp_path / "backups").glob("indonesian_sync_*/created.json"))
    assert len(journals) == 1
    assert json.loads(journals[0].read_text()) == inverse_ids(client)
    assert sync(client, tmp_path).created == 1
    assert len(inverse_ids(client)) == 2


def test_silent_field_failure_is_detected_in_final_verification(tmp_path, monkeypatch):
    client = IndonesianAnki()
    monkeypatch.setattr(client, "update_note_fields", lambda *args: None)
    with pytest.raises(AnkiClientError, match="verification"):
        sync(client, tmp_path)


def test_indonesian_workflow_leaves_chinese_notes_and_warehouse_artifacts_untouched(
    tmp_path,
):
    client = IndonesianAnki()
    client.put(
        1000, "你好", "halo", deck="🇨🇳::🇨🇳", model="中文", tags=["token_duplicate"]
    )
    client.put(1100, "hello", "halo", deck="🇨🇳::🇦🇺", model="Lang")
    client.put(1200, "halo", "hello", deck="🇨🇳::🇮🇩", model="Lang")
    before = deepcopy(
        {note_id: client.notes[note_id] for note_id in [1000, 1100, 1200]}
    )
    artifact = tmp_path / "data/bronze/anki/live.json"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("existing Chinese snapshot")
    sync(client, tmp_path)
    assert {note_id: client.notes[note_id] for note_id in [1000, 1100, 1200]} == before
    assert artifact.read_text() == "existing Chinese snapshot"


def test_empty_source_deck_has_no_mutations_and_existing_orphan_loses_sequence(
    tmp_path,
):
    client = IndonesianAnki()
    client.delete(100)
    client.delete(200)
    result = sync(client, tmp_path)
    assert result.sources == result.created == result.updated == 0
    assert client.writes == []
    client.put(
        300,
        "hello",
        "halo",
        deck=TARGET_DECK,
        tags=[LEGACY_SOURCE_TAG_PREFIX + "100", "user_tag"],
    )
    result = sync(client, tmp_path)
    assert result.sources == result.created == 0 and result.orphans == 1
    assert value(client, 300, "Sequence") == ""
    assert {"user_tag", ISSUE_PREFIX + "missing_source"}.issubset(
        client.notes[300]["tags"]
    )


@pytest.mark.parametrize(
    "source,target,unrelated",
    [
        (SOURCE_DECK, TARGET_DECK, "🇨🇳::🇮🇩"),
        ("Learning_🇮🇩*", "Learning_🇮🇩*::🇦🇺", "LearningX🇮🇩Extra"),
    ],
)
def test_native_anki_queries_exclude_children_and_escape_literal_deck_names(
    tmp_path, monkeypatch, source, target, unrelated
):
    collection_module = pytest.importorskip("anki.collection")
    collection = collection_module.Collection(str(tmp_path / "collection.anki2"))
    try:
        model = collection.models.by_name("Basic")
        assert model is not None
        client = IndonesianAnki()
        client.notes.clear()
        client.decks.clear()
        client.names = [source, target]
        for front, back, deck in [
            ("halo", "hello", source),
            ("terima kasih", "thank you", source),
            ("hello", "halo", target + "::Phrases"),
            ("child source", "", source + "::Other"),
            ("nested child source", "", source + "::Other::Old"),
            ("unrelated source", "", unrelated),
        ]:
            note = collection.new_note(model)
            note["Front"], note["Back"] = front, back
            collection.add_note(note, collection.decks.id(deck))
            client.put(note.id, front, back, deck=deck)
        monkeypatch.setattr(client, "find_notes", collection.find_notes)
        result = sync(
            client, tmp_path, source_deck=source, target_deck=target, dry_run=True
        )
        assert (result.sources, result.matched, result.created) == (2, 1, 1)
        plan = json.loads((result.run_dir / "plan.json").read_text())
        assert len(plan["additions"]) == 1
        assert plan["additions"][0]["fields"] == {
            "Front": "thank you",
            "Back": "terima kasih",
            "Sequence": "000002",
        }
        assert client.writes == []
    finally:
        collection.close()


def test_native_note_split_across_source_and_english_decks_is_rejected(
    tmp_path, monkeypatch
):
    collection_module = pytest.importorskip("anki.collection")
    collection = collection_module.Collection(str(tmp_path / "collection.anki2"))
    try:
        model = collection.models.by_name("Basic (and reversed card)")
        assert model is not None
        source_id = collection.decks.id(SOURCE_DECK)
        target_id = collection.decks.id(TARGET_DECK)
        note = collection.new_note(model)
        note["Front"], note["Back"] = "halo", "hello"
        collection.add_note(note, source_id)
        cards = note.cards()
        assert len(cards) == 2
        cards[1].did = target_id
        collection.update_card(cards[1])
        client = IndonesianAnki()
        client.notes.clear()
        client.decks.clear()
        client.put(note.id, "halo", "hello")
        monkeypatch.setattr(client, "find_notes", collection.find_notes)
        with pytest.raises(ValueError, match="both source and English"):
            sync(client, tmp_path)
        assert client.writes == []
    finally:
        collection.close()


def test_cli_dry_run_previews_complete_workflow_without_mutations(
    tmp_path, monkeypatch
):
    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    client = IndonesianAnki()
    before = deepcopy(client.notes)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    result = CliRunner().invoke(app, ["sync-indonesian", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "sources=2" in result.output and "created=2" in result.output
    assert "dry_run=True" in result.output
    assert client.notes == before and client.writes == []
    assert list((tmp_path / "data/shared/backups").glob("indonesian_sync_*/plan.json"))


def test_cli_default_sync_creates_inverses_and_reruns_without_writes(
    tmp_path, monkeypatch
):
    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    client = IndonesianAnki()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    runner = CliRunner()
    first = runner.invoke(app, ["sync-indonesian"])
    assert first.exit_code == 0, first.output
    assert "sources=2" in first.output and "created=2" in first.output
    assert len(inverse_ids(client)) == 2
    client.writes.clear()
    second = runner.invoke(app, ["sync-indonesian"])
    assert second.exit_code == 0, second.output
    assert "updated=0" in second.output and "created=0" in second.output
    assert client.writes == []


def test_cli_reports_orphans_and_succeeds_after_synchronizing_valid_sources(
    tmp_path, monkeypatch
):
    from anki_warehouse.cli import app
    from typer.testing import CliRunner

    client = IndonesianAnki()
    client.put(300, "unrelated English", "unrelated Indonesian", deck=TARGET_DECK)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    result = CliRunner().invoke(app, ["sync-indonesian"])
    assert result.exit_code == 0, result.output
    assert "sources=2" in result.output and "created=2" in result.output
    assert "orphans=1" in result.output
    assert value(client, 300, "Sequence") == ""
    assert ISSUE_PREFIX + "missing_source" in client.notes[300]["tags"]
    assert value(client, inverse_for(client, 100), "Front") == "hello"
    assert value(client, inverse_for(client, 200), "Front") == "thank you"


def test_cli_entrypoint_tags_missing_source_translation_and_reports_browser_search(
    tmp_path, monkeypatch, capsys
):
    from anki_warehouse.cli import main

    client = IndonesianAnki()
    client.notes[100]["fields"]["Back"]["value"] = "<br>"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("anki_warehouse.cli.AnkiClient", lambda url: client)
    with pytest.raises(SystemExit) as exc:
        main(["sync-indonesian"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert "issues=1" in output and "skipped=1" in output
    assert "tag:" + ISSUE_PREFIX + "*" in output
    assert ISSUE_PREFIX + "missing_back" in client.notes[100]["tags"]
    assert value(client, 100, "Back") == "<br>"
    assert value(client, inverse_for(client, 200), "Front") == "thank you"


def test_tag_only_run_detects_silently_failed_quality_tag_write(tmp_path, monkeypatch):
    client = IndonesianAnki()
    client.delete(200)
    client.notes[100]["modelName"] = "Basic"
    monkeypatch.setattr(client, "add_tags", lambda *args: None)
    with pytest.raises(AnkiClientError, match="verification"):
        sync(client, tmp_path)
    assert client.writes == []


def test_sequence_is_the_key_and_legacy_source_tags_are_removed(tmp_path):
    client = IndonesianAnki()
    client.notes[100]["fields"]["Sequence"]["value"] = "000042"
    client.notes[200]["fields"]["Sequence"]["value"] = "000099"
    client.put(
        300,
        "edited English",
        "edited inverse",
        deck=TARGET_DECK,
        sequence="42",
        tags=[LEGACY_SOURCE_TAG_PREFIX + "200", "personal"],
    )
    result = sync(client, tmp_path)
    assert result.matched == 1 and result.created == 1
    assert inverse_for(client, 100) == 300
    assert value(client, 300, "Front") == "hello"
    assert value(client, 300, "Back") == "halo"
    assert value(client, 300, "Sequence") == "000001"
    assert client.notes[300]["tags"] == ["personal"]
    assert not any(
        tag.startswith(LEGACY_SOURCE_TAG_PREFIX)
        for note in client.notes.values()
        for tag in note["tags"]
    )
    assert not any(
        write[0] == "tags_add" and LEGACY_SOURCE_TAG_PREFIX in write[2]
        for write in client.writes
    )


def test_identical_text_with_distinct_sequences_keeps_separate_counterparts(tmp_path):
    client = IndonesianAnki()
    client.notes[200]["fields"]["Front"]["value"] = "halo"
    client.notes[200]["fields"]["Back"]["value"] = "hello"
    result = sync(client, tmp_path)
    assert result.created == 2 and result.issues == 0
    first, second = inverse_for(client, 100), inverse_for(client, 200)
    assert first != second
    client.notes[200]["fields"]["Back"]["value"] = "hi"
    assert sync(client, tmp_path).created == 0
    assert inverse_for(client, 100) == first and inverse_for(client, 200) == second
    assert value(client, first, "Front") == "hello"
    assert value(client, second, "Front") == "hi"


def test_deleted_english_counterpart_is_recreated_without_replacing_survivors(tmp_path):
    client = IndonesianAnki()
    sync(client, tmp_path)
    first, second = inverse_for(client, 100), inverse_for(client, 200)
    client.delete(first)
    client.put(400, "selamat pagi", "good morning")
    assert sync(client, tmp_path).created == 2
    assert inverse_for(client, 200) == second
    assert inverse_for(client, 100) != first
    assert value(client, inverse_for(client, 400), "Sequence") == "000003"


def test_new_source_inserted_before_existing_notes_renumbers_the_existing_pairs(
    tmp_path,
):
    client = IndonesianAnki()
    sync(client, tmp_path)
    first, second = inverse_for(client, 100), inverse_for(client, 200)
    client.put(50, "selamat pagi", "good morning")
    result = sync(client, tmp_path)
    assert result.created == 1
    assert inverse_for(client, 100) == first and inverse_for(client, 200) == second
    assert value(client, first, "Sequence") == "000002"
    assert value(client, second, "Sequence") == "000003"
    assert value(client, inverse_for(client, 50), "Sequence") == "000001"


def test_missing_translation_still_moves_both_sequences_when_a_gap_closes(tmp_path):
    client = IndonesianAnki()
    sync(client, tmp_path)
    target = inverse_for(client, 200)
    before = deepcopy(client.notes[target]["fields"])
    client.delete(100)
    client.notes[200]["fields"]["Back"]["value"] = "<br>"
    result = sync(client, tmp_path)
    assert result.created == 0 and result.skipped == 1
    assert (
        value(client, 200, "Sequence") == value(client, target, "Sequence") == "000001"
    )
    assert value(client, target, "Front") == before["Front"]["value"]
    assert value(client, target, "Back") == before["Back"]["value"]
    client.notes[200]["fields"]["Back"]["value"] = "thanks"
    assert sync(client, tmp_path).created == 0
    assert inverse_for(client, 200) == target
    assert value(client, target, "Front") == "thanks"


@pytest.mark.parametrize("duplicate_deck", [SOURCE_DECK, TARGET_DECK])
def test_duplicate_sequence_tags_the_group_without_overwriting_or_blocking_other_cards(
    tmp_path, duplicate_deck
):
    client = IndonesianAnki()
    sync(client, tmp_path)
    first = inverse_for(client, 100)
    client.put(
        400,
        "other" if duplicate_deck == SOURCE_DECK else "hello",
        "translation" if duplicate_deck == SOURCE_DECK else "halo",
        deck=duplicate_deck,
        sequence="000001",
    )
    client.notes[200]["fields"]["Back"]["value"] = "thanks"
    before = deepcopy(client.notes[first]["fields"])
    result = sync(client, tmp_path)
    assert result.skipped >= 1
    assert ISSUE_PREFIX + "duplicate_sequence" in client.notes[100]["tags"]
    assert ISSUE_PREFIX + "duplicate_sequence" in client.notes[400]["tags"]
    assert client.notes[first]["fields"] == before
    assert value(client, inverse_for(client, 200), "Front") == "thanks"
    client.writes.clear()
    assert sync(client, tmp_path).updated == 0
    assert client.writes == []
    client.delete(400)
    repaired = sync(client, tmp_path)
    assert repaired.created == repaired.issues == 0
    assert inverse_for(client, 100) == first


def test_different_populated_sequences_are_distinct_even_with_identical_content(
    tmp_path,
):
    client = IndonesianAnki()
    client.notes[100]["fields"]["Sequence"]["value"] = "000001"
    client.notes[200]["fields"]["Sequence"]["value"] = "000002"
    client.put(
        300, "hello", "halo", deck=TARGET_DECK, sequence="000050", tags=["personal"]
    )
    result = sync(client, tmp_path)
    assert result.created == 2 and result.orphans == 1
    assert inverse_for(client, 100) != 300
    assert value(client, 300, "Sequence") == ""
    assert "personal" in client.notes[300]["tags"]


def test_numbered_counterpart_with_empty_fields_is_repaired_by_its_key(tmp_path):
    client = IndonesianAnki()
    client.notes[100]["fields"]["Sequence"]["value"] = "000001"
    client.put(300, "", "<br>", deck=TARGET_DECK, sequence="000001", tags=["personal"])
    result = sync(client, tmp_path)
    assert result.created == 1 and result.issues == 0
    assert inverse_for(client, 100) == 300
    assert (
        value(client, 300, "Front") == "hello" and value(client, 300, "Back") == "halo"
    )
    assert "personal" in client.notes[300]["tags"]


@pytest.mark.parametrize("field_write", range(1, 7))
@pytest.mark.parametrize("committed", [False, True])
def test_interrupted_initial_sequence_writes_resume_after_source_edits(
    tmp_path, monkeypatch, field_write, committed
):
    client = IndonesianAnki()
    update = client.update_note_fields
    calls = 0
    failed = False

    def fail_once(note_id, fields):
        nonlocal calls, failed
        calls += 1
        if not failed and calls == field_write:
            failed = True
            if committed:
                update(note_id, fields)
            raise AnkiClientError("interrupted Sequence move")
        return update(note_id, fields)

    monkeypatch.setattr(client, "update_note_fields", fail_once)
    with pytest.raises(AnkiClientError, match="interrupted"):
        sync(client, tmp_path)
    before_ids = inverse_ids(client)
    client.notes[100]["fields"]["Front"]["value"] = "hai"
    client.notes[100]["fields"]["Back"]["value"] = "hi"
    sync(client, tmp_path)
    assert len(inverse_ids(client)) == 2
    assert set(before_ids).issubset(inverse_ids(client))
    assert value(client, inverse_for(client, 100), "Front") == "hi"
    assert value(client, inverse_for(client, 100), "Back") == "hai"
    assert value(client, inverse_for(client, 200), "Front") == "thank you"
    assert not list((tmp_path / "backups").glob(".indonesian_sequence_*.json"))
    client.writes.clear()
    assert sync(client, tmp_path).updated == 0
    assert client.writes == []


@pytest.mark.parametrize("field_write", range(1, 6))
@pytest.mark.parametrize("committed", [False, True])
def test_interrupted_gap_closure_preserves_counterpart_ids_and_correct_fields(
    tmp_path, monkeypatch, field_write, committed
):
    client = IndonesianAnki()
    client.put(300, "selamat pagi", "good morning")
    sync(client, tmp_path)
    second, third = inverse_for(client, 200), inverse_for(client, 300)
    client.delete(100)
    update = client.update_note_fields
    calls = 0
    failed = False

    def fail_once(note_id, fields):
        nonlocal calls, failed
        calls += 1
        if not failed and calls == field_write:
            failed = True
            if committed:
                update(note_id, fields)
            raise AnkiClientError("interrupted gap closure")
        return update(note_id, fields)

    monkeypatch.setattr(client, "update_note_fields", fail_once)
    with pytest.raises(AnkiClientError, match="interrupted"):
        sync(client, tmp_path)
    client.notes[200]["fields"]["Front"]["value"] = "selamat malam"
    client.notes[200]["fields"]["Back"]["value"] = "good evening"
    result = sync(client, tmp_path)
    assert result.created == 0
    assert inverse_for(client, 200) == second and inverse_for(client, 300) == third
    assert value(client, second, "Front") == "good evening"
    assert value(client, third, "Front") == "good morning"
    assert value(client, second, "Sequence") == "000001"
    assert value(client, third, "Sequence") == "000002"


def test_pending_renumber_preview_and_source_deletion_recover_without_reassigning_history(
    tmp_path, monkeypatch
):
    client = IndonesianAnki()
    client.put(300, "selamat pagi", "good morning")
    sync(client, tmp_path)
    second, third = inverse_for(client, 200), inverse_for(client, 300)
    client.delete(100)
    update = client.update_note_fields
    failed = False

    def fail_after_source_move(note_id, fields):
        nonlocal failed
        update(note_id, fields)
        if not failed and note_id == 200 and "Sequence" in fields:
            failed = True
            raise AnkiClientError("interrupted renumber")

    monkeypatch.setattr(client, "update_note_fields", fail_after_source_move)
    with pytest.raises(AnkiClientError):
        sync(client, tmp_path)
    journal = next((tmp_path / "backups").glob(".indonesian_sequence_*.json"))
    before_journal = journal.read_bytes()
    before = deepcopy(client.notes)
    client.writes.clear()
    sync(client, tmp_path, dry_run=True)
    assert client.notes == before and client.writes == []
    assert journal.read_bytes() == before_journal
    client.delete(200)
    result = sync(client, tmp_path)
    assert result.created == 0
    assert inverse_for(client, 300) == third
    assert value(client, third, "Sequence") == "000001"
    assert value(client, second, "Sequence") == ""
    assert value(client, second, "Front") == "thank you"
    assert ISSUE_PREFIX + "missing_source" in client.notes[second]["tags"]
    assert not journal.exists()


@pytest.mark.parametrize("committed", [False, True])
def test_interrupted_adoption_uses_sequence_after_source_content_changes(
    tmp_path, monkeypatch, committed
):
    client = IndonesianAnki()
    client.delete(200)
    client.put(300, "hello", "halo", deck=TARGET_DECK, tags=["personal"])
    update = client.update_note_fields
    failed = False

    def fail_on_target(note_id, fields):
        nonlocal failed
        if not failed and note_id == 300 and "Sequence" in fields:
            failed = True
            if committed:
                update(note_id, fields)
            raise AnkiClientError("interrupted adoption")
        return update(note_id, fields)

    monkeypatch.setattr(client, "update_note_fields", fail_on_target)
    with pytest.raises(AnkiClientError):
        sync(client, tmp_path)
    client.notes[100]["fields"]["Front"]["value"] = "selamat pagi"
    client.notes[100]["fields"]["Back"]["value"] = "good morning"
    assert sync(client, tmp_path).created == 0
    assert inverse_for(client, 100) == 300
    assert value(client, 300, "Front") == "good morning"
    assert value(client, 300, "Back") == "selamat pagi"
    assert client.notes[300]["tags"] == ["personal"]


def test_pending_move_schema_conflict_is_tagged_while_other_sources_sync(
    tmp_path, monkeypatch
):
    client = IndonesianAnki()
    sync(client, tmp_path)
    target = inverse_for(client, 200)
    client.delete(100)
    update = client.update_note_fields
    failed = False

    def fail_on_target(note_id, fields):
        nonlocal failed
        if not failed and note_id == target and "Sequence" in fields:
            failed = True
            raise AnkiClientError("interrupted renumber")
        return update(note_id, fields)

    monkeypatch.setattr(client, "update_note_fields", fail_on_target)
    with pytest.raises(AnkiClientError):
        sync(client, tmp_path)
    client.notes[target]["modelName"] = "Basic"
    before = deepcopy(client.notes[target]["fields"])
    client.put(400, "selamat pagi", "good morning")
    result = sync(client, tmp_path)
    assert result.created == 1 and result.skipped == 1
    assert client.notes[target]["fields"] == before
    assert ISSUE_PREFIX + "sequence_conflict" in client.notes[target]["tags"]
    assert value(client, inverse_for(client, 400), "Front") == "good morning"
    client.notes[target]["modelName"] = MODEL
    repaired = sync(client, tmp_path)
    assert (
        repaired.created == 0 and repaired.issues == 1
    )  # the deleted source's orphan remains
    assert inverse_for(client, 200) == target
    assert value(client, target, "Sequence") == "000001"
    assert value(client, inverse_for(client, 400), "Sequence") == "000002"
    assert not list((tmp_path / "backups").glob(".indonesian_sequence_*.json"))


def test_ambiguous_unnumbered_adoption_keeps_fields_and_resumes_after_duplicate_removed(
    tmp_path,
):
    client = IndonesianAnki()
    client.put(300, "hello", "halo", deck=TARGET_DECK)
    client.put(400, "<b>hello</b>", "halo", deck=TARGET_DECK)
    before = deepcopy(client.notes[300]["fields"])
    result = sync(client, tmp_path)
    assert result.created == 1 and result.skipped == 1
    assert ISSUE_PREFIX + "ambiguous_counterpart" in client.notes[100]["tags"]
    assert client.notes[300]["fields"] == before
    client.delete(400)
    repaired = sync(client, tmp_path)
    assert repaired.created == repaired.issues == 0
    assert inverse_for(client, 100) == 300


def test_wrong_type_orphan_reserves_its_number_until_it_can_be_cleared(tmp_path):
    client = IndonesianAnki()
    client.put(
        300,
        "unrelated",
        "translation",
        deck=TARGET_DECK,
        model="Basic",
        sequence="000001",
    )
    result = sync(client, tmp_path)
    assert result.created == 2 and result.orphans == 1
    assert value(client, 300, "Sequence") == "000001"
    assert value(client, 100, "Sequence") == "000002"
    assert value(client, 200, "Sequence") == "000003"
    client.notes[300]["modelName"] = MODEL
    assert sync(client, tmp_path).created == 0
    assert value(client, 300, "Sequence") == ""
    assert value(client, 100, "Sequence") == "000001"
    assert value(client, 200, "Sequence") == "000002"
