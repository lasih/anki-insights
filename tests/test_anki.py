from unittest.mock import Mock

import pytest
import requests

from anki_insights.anki import AnkiClient, AnkiClientError, deck_query, tag_query


def test_quoted_deck_query():
    assert deck_query('a "quote" \\ path') == 'deck:"a \\"quote\\" \\\\ path"'


@pytest.mark.parametrize(
    ("name", "query"),
    [
        ("English_*", r'deck:"English\_\*"'),
        (r"a\_*", r'deck:"a\\\_\*"'),
        ('a_"quote"\\*', r'deck:"a\_\"quote\"\\\*"'),
    ],
)
def test_deck_names_escape_wildcards(name, query):
    assert deck_query(name) == query


@pytest.mark.parametrize(
    ("name", "unrelated"),
    [
        ("English_1", "EnglishA1"),
        ("English*", "EnglishExtra"),
        ("🇨🇳::🇨🇳", "🇨🇳::🇦🇺"),
    ],
)
def test_literal_deck_query_in_anki_collection(tmp_path, name, unrelated):
    collection_module = pytest.importorskip("anki.collection")
    collection = collection_module.Collection(str(tmp_path / "collection.anki2"))
    try:
        notetype = collection.models.by_name("Basic")
        assert notetype is not None
        note_ids = []
        for deck_name in (name, f"{name}::Child", unrelated, f"{unrelated}::Child"):
            deck_id = collection.decks.id(deck_name)
            anki_note = collection.new_note(notetype)
            anki_note["Front"] = deck_name
            collection.add_note(anki_note, deck_id)
            note_ids.append(anki_note.id)
        assert set(collection.find_notes(deck_query(name))) == set(note_ids[:2])
    finally:
        collection.close()


def test_quoted_literal_tag_query():
    assert tag_query('a_"quote"\\*') == r'tag:"a\_\"quote\"\\\*"'


def test_remove_tags_batches_only_requested_notes(monkeypatch):
    client = AnkiClient(batch_size=2)
    invoke = Mock()
    monkeypatch.setattr(client, "_invoke", invoke)
    client.remove_tags([1, 2, 3], "token_duplicate custom_review")
    assert [call.args for call in invoke.call_args_list] == [
        ("removeTags",),
        ("removeTags",),
    ]
    assert [call.kwargs for call in invoke.call_args_list] == [
        {"notes": [1, 2], "tags": "token_duplicate custom_review"},
        {"notes": [3], "tags": "token_duplicate custom_review"},
    ]
    invoke.reset_mock()
    client.remove_tags([], "custom_review")
    invoke.assert_not_called()


def test_client_request_contract(monkeypatch):
    response = Mock()
    response.json.return_value = {"result": [10], "error": None}
    post = Mock(return_value=response)
    monkeypatch.setattr("anki_insights.anki.requests.post", post)
    assert AnkiClient("http://test", timeout=12).find_notes('deck:"test"') == [10]
    post.assert_called_once_with(
        "http://test",
        json={"action": "findNotes", "version": 6, "params": {"query": 'deck:"test"'}},
        timeout=12,
    )
    response.raise_for_status.assert_called_once()


@pytest.mark.parametrize(
    "error", [requests.ConnectionError, requests.Timeout, requests.HTTPError]
)
def test_transport_errors(monkeypatch, error):
    monkeypatch.setattr(
        "anki_insights.anki.requests.post", Mock(side_effect=error("failed"))
    )
    with pytest.raises(
        AnkiClientError, match=f"request failed during findNotes \\({error.__name__}\\)"
    ):
        AnkiClient().find_notes("x")


@pytest.mark.parametrize(
    "payload", [None, [], {}, {"result": None}, {"result": None, "error": "bad query"}]
)
def test_invalid_responses(monkeypatch, payload):
    response = Mock()
    response.json.return_value = payload
    monkeypatch.setattr("anki_insights.anki.requests.post", Mock(return_value=response))
    with pytest.raises(AnkiClientError):
        AnkiClient().find_notes("x")


def test_invalid_json(monkeypatch):
    response = Mock()
    response.json.side_effect = ValueError("invalid")
    monkeypatch.setattr("anki_insights.anki.requests.post", Mock(return_value=response))
    with pytest.raises(AnkiClientError, match="invalid JSON"):
        AnkiClient().find_notes("x")


@pytest.mark.parametrize("error", ["", False, 0, []])
def test_only_null_error_means_success(monkeypatch, error):
    response = Mock()
    response.json.return_value = {"result": [], "error": error}
    monkeypatch.setattr("anki_insights.anki.requests.post", Mock(return_value=response))
    with pytest.raises(AnkiClientError):
        AnkiClient().find_notes("x")


def test_batching_preserves_order_and_failed_creation_slots(monkeypatch):
    client = AnkiClient(batch_size=2)
    records = [{"noteId": i, "fields": {}} for i in range(1, 6)]
    invoke = Mock(side_effect=[records[:2], records[2:4], records[4:]])
    monkeypatch.setattr(client, "_invoke", invoke)
    assert client.get_notes([1, 2, 3, 4, 5]) == records
    assert [call.kwargs["notes"] for call in invoke.call_args_list] == [
        [1, 2],
        [3, 4],
        [5],
    ]
    invoke.reset_mock(side_effect=True)
    invoke.side_effect = [[101, None], [103]]
    assert client.add_notes([{}, {}, {}]) == [101, None, 103]
    invoke.reset_mock(side_effect=True)
    client.add_tags([1, 2, 3], "flag")
    assert [call.kwargs for call in invoke.call_args_list] == [
        {"notes": [1, 2], "tags": "flag"},
        {"notes": [3], "tags": "flag"},
    ]
    invoke.reset_mock()
    assert client.get_notes([]) == client.add_notes([]) == []
    client.add_tags([], "flag")
    invoke.assert_not_called()


def test_invalid_batch_size():
    with pytest.raises(ValueError):
        AnkiClient(batch_size=0)


@pytest.mark.parametrize("size", [0, -1, True, 1.5])
def test_batch_size_must_be_a_positive_integer(size):
    with pytest.raises(ValueError, match="positive integer"):
        AnkiClient(batch_size=size)


def test_note_iteration_fetches_only_as_consumed(monkeypatch):
    client = AnkiClient(batch_size=2)
    get_notes = Mock(side_effect=lambda ids: ids)
    monkeypatch.setattr(client, "get_notes", get_notes)
    notes = client.iter_notes(iter([1, 2, 3, 4, 5]))
    get_notes.assert_not_called()
    assert next(notes) == 1
    get_notes.assert_called_once_with([1, 2])
    assert next(notes) == 2
    assert get_notes.call_count == 1
    assert list(notes) == [3, 4, 5]
    assert [call.args[0] for call in get_notes.call_args_list] == [[1, 2], [3, 4], [5]]


@pytest.mark.parametrize("response", [None, {}, [], [101]])
def test_incomplete_batch_responses_raise(monkeypatch, response):
    client = AnkiClient()
    monkeypatch.setattr(client, "_invoke", Mock(return_value=response))
    with pytest.raises(AnkiClientError, match="number of results"):
        client.add_notes([{}, {}])


@pytest.mark.parametrize("response", [None, {}, ["1"], [True], [None]])
def test_find_notes_rejects_invalid_ids(monkeypatch, response):
    client = AnkiClient()
    monkeypatch.setattr(client, "_invoke", Mock(return_value=response))
    with pytest.raises(AnkiClientError, match="invalid note IDs"):
        client.find_notes("test")


@pytest.mark.parametrize(
    "response", [[None], [{}], [{"noteId": 2}], [{"noteId": True}]]
)
def test_get_notes_rejects_missing_or_mismatched_ids(monkeypatch, response):
    client = AnkiClient()
    monkeypatch.setattr(client, "_invoke", Mock(return_value=response))
    with pytest.raises(AnkiClientError, match="missing or mismatched"):
        client.get_notes([1])


@pytest.mark.parametrize("response", [["101"], [True], [{}]])
def test_add_notes_rejects_invalid_ids(monkeypatch, response):
    client = AnkiClient()
    monkeypatch.setattr(client, "_invoke", Mock(return_value=response))
    with pytest.raises(AnkiClientError, match="invalid note IDs"):
        client.add_notes([{}])


@pytest.mark.parametrize(
    ("method", "items", "response"),
    [
        ("get_notes", [1, 2], [{"noteId": 2}]),
        ("add_notes", [{}, {}], [True]),
    ],
)
def test_invalid_batch_stops_before_the_next_request(
    monkeypatch, method, items, response
):
    client = AnkiClient(batch_size=1)
    invoke = Mock(return_value=response)
    monkeypatch.setattr(client, "_invoke", invoke)
    with pytest.raises(AnkiClientError):
        getattr(client, method)(items)
    invoke.assert_called_once()


@pytest.mark.parametrize(
    ("method", "args", "action", "params"),
    [
        ("deck_names", (), "deckNames", {}),
        ("model_names", (), "modelNames", {}),
        ("model_field_names", ("中文",), "modelFieldNames", {"modelName": "中文"}),
    ],
)
def test_model_and_deck_discovery_validates_response(
    monkeypatch, method, args, action, params
):
    client = AnkiClient()
    invoke = Mock(return_value=["Front", "Pinyin"])
    monkeypatch.setattr(client, "_invoke", invoke)
    assert getattr(client, method)(*args) == ["Front", "Pinyin"]
    invoke.assert_called_once_with(action, **params)
    for invalid in [None, {}, [1], [""]]:
        invoke.return_value = invalid
        with pytest.raises(AnkiClientError, match="invalid names"):
            getattr(client, method)(*args)


def test_field_update_preserves_exact_model_field_names(monkeypatch):
    client = AnkiClient()
    invoke = Mock()
    monkeypatch.setattr(client, "_invoke", invoke)
    client.update_note_fields(123, {"Pinyin": "ni2 hao3"})
    invoke.assert_called_once_with(
        "updateNoteFields", note={"id": 123, "fields": {"Pinyin": "ni2 hao3"}}
    )


def test_sequence_field_is_appended_without_reordering_existing_fields(monkeypatch):
    client = AnkiClient()
    invoke = Mock()
    monkeypatch.setattr(client, "_invoke", invoke)
    client.add_model_field("中文", "Sequence")
    invoke.assert_called_once_with(
        "modelFieldAdd", modelName="中文", fieldName="Sequence"
    )


@pytest.mark.parametrize(
    ("model_name", "values", "updates"),
    [
        (
            "中文",
            {"Front": "你好", "Pinyin": "old", "Back": "Halo", "English": "Hello"},
            {"Pinyin": "ni2 hao3", "Sequence": "000001"},
        ),
        (
            "Lang",
            {"Front": "old", "Back": "old", "Hanzi": "你好"},
            {"Front": "Hello", "Back": "Halo", "Hanzi": "你好", "Sequence": "000001"},
        ),
    ],
)
def test_native_note_edits_and_sequence_migration_preserve_review_state(
    tmp_path, monkeypatch, model_name, values, updates
):
    """Exercise the backend operations used by AnkiConnect on a reviewed card."""
    collection_module = pytest.importorskip("anki.collection")
    cards_module = pytest.importorskip("anki.cards")
    collection = collection_module.Collection(str(tmp_path / "collection.anki2"))
    try:
        model = collection.models.new(model_name)
        for name in values:
            collection.models.add_field(model, collection.models.new_field(name))
        template = collection.models.new_template("Card")
        template.update(qfmt="{{Front}}", afmt="{{Back}}")
        collection.models.add_template(model, template)
        model_id = collection.models.add_dict(model).id
        model = collection.models.get(model_id)
        note = collection.new_note(model)
        for name, value in values.items():
            note[name] = value
        note.tags = ["keep", "old"]
        deck_id = collection.decks.id("Scheduling test")
        collection.add_note(note, deck_id)
        collection.decks.select(deck_id)
        card = collection.sched.getCard()
        assert card is not None
        collection.sched.answerCard(card, 4)
        card = collection.get_card(card.id)
        assert card.reps == 1 and card.ivl > 0
        card.memory_state = cards_module.FSRSMemoryState(stability=12.0, difficulty=4.5)
        card.custom_data = '{"preserve":"custom scheduling data"}'
        collection.update_card(card)
        # Compare all scheduling data, including FSRS storage, and the real review log.
        scheduling_query = "select id, nid, did, ord, type, queue, due, ivl, factor, reps, lapses, left, odue, odid, flags, data from cards order by id"
        before = collection.db.all(scheduling_query)
        reviews = collection.db.all("select * from revlog order by id")
        assert reviews

        def native_action(action, **params):
            if action == "modelFieldAdd":
                target = collection.models.by_name(params["modelName"])
                collection.models.add_field(
                    target, collection.models.new_field(params["fieldName"])
                )
                collection.models.update_dict(target)
            elif action == "updateNoteFields":
                target = collection.get_note(params["note"]["id"])
                for name, value in params["note"]["fields"].items():
                    target[name] = value
                collection.update_note(target, skip_undo_entry=True)
            elif action == "addTags":
                collection.tags.bulk_add(params["notes"], params["tags"])
            elif action == "removeTags":
                collection.tags.bulk_remove(params["notes"], params["tags"])
            else:
                pytest.fail(f"Unexpected Anki operation: {action}")

        client = AnkiClient()
        monkeypatch.setattr(client, "_invoke", native_action)
        client.add_model_field(model_name, "Sequence")
        client.update_note_fields(note.id, updates)
        client.add_tags([note.id], "token_duplicate")
        client.remove_tags([note.id], "old")
        updated = collection.get_note(note.id)
        assert all(updated[name] == value for name, value in updates.items())
        assert set(updated.tags) == {"keep", "token_duplicate"}
        assert collection.db.all(scheduling_query) == before
        assert collection.db.all("select * from revlog order by id") == reviews
    finally:
        collection.close()
