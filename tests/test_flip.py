import json
import sys

import pytest

from anki_insights import anki, cli
from anki_insights.flip import plan_flip

pytestmark = pytest.mark.usefixtures("five_decks")


def note(nid, front, back, model="Basic"):
    return {
        "noteId": nid,
        "modelName": model,
        "tags": ["!DUPLICATED"],
        "fields": {"Front": {"value": front}, "Back": {"value": back}},
    }


@pytest.fixture
def collection(monkeypatch):
    decks = {"🇦🇺": [], "🇪🇸": []}
    writes = []

    def call(action, **params):
        if action == "deckNames":
            return list(decks)
        if action == "modelFieldNames":
            return ["Front", "Back"]
        if action == "modelTemplates":
            return {"Card 1": {}}
        assert action == "addNotes"
        writes.append(params["notes"])
        ids = []
        for new in params["notes"]:
            target = decks[new["deckName"]]
            fields = new["fields"]
            nid = 1000 + len(target)
            target.append(note(nid, fields["Front"], fields["Back"], new["modelName"]))
            ids.append(nid)
        return ids

    def read(deck):
        return sorted(decks[deck], key=lambda n: n["noteId"])

    monkeypatch.setattr(anki, "iter_notes_in_deck", read)
    monkeypatch.setattr(anki, "call", call)
    return decks, writes


def run(*args):
    return cli.run(cli.parser().parse_args(args))


def test_flip_matches_whole_phrases_and_preserves_original_fields(collection):
    decks, writes = collection
    decks["🇪🇸"] = [
        note(1, "<b>HOLA</b>&nbsp; café [sound:a.mp3]", "Different answer"),
        note(2, "café", "coffee"),
        note(3, "con leche", "with milk"),
    ]
    decks["🇦🇺"] = [
        note(9, "later", "CAFÉ con leche"),
        note(4, "hello coffee", " hola <br>cafe\u0301 "),
        note(5, "<i>latte</i>", "Café <b>con leche</b>"),
        note(6, "question", "café?"),
        note(7, "no accent", "cafe"),
        note(8, "wrong order", "leche con café"),
        note(10, "[sound:silence.mp3]", "empty"),
        note(11, "empty", "<br>"),
    ]
    plan = plan_flip("🇦🇺", "🇪🇸")
    assert (plan.existing, plan.repeated, plan.empty) == (1, 1, 2)
    assert not writes
    assert len(plan.apply()) == 4
    assert [n["fields"]["Front"] for n in writes[0]] == [
        "Café <b>con leche</b>",
        "café?",
        "cafe",
        "leche con café",
    ]
    assert writes[0][0] == {
        "deckName": "🇪🇸",
        "modelName": "Basic",
        "fields": {"Front": "Café <b>con leche</b>", "Back": "<i>latte</i>"},
        "options": {
            "allowDuplicate": False,
            "duplicateScope": "deck",
            "duplicateScopeOptions": {"checkChildren": False, "checkAllModels": True},
        },
    }


def test_preview_apply_repeat_and_reverse(collection, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola")]
    assert run("--flip", "en", "es", "--dry-run") == 0
    assert "1 to create" in capsys.readouterr().out
    assert not writes
    assert run("--flip", "en", "es") == 0
    assert run("--flip", "en", "es") == 0
    assert run("--flip", "es", "en") == 0
    assert len(writes) == 1
    decks["🇪🇸"].append(note(2, "Gracias", "Thanks"))
    assert run("--flip", "es", "en") == 0
    assert writes[1][0]["fields"] == {"Front": "Thanks", "Back": "Gracias"}
    assert not list(tmp_path.iterdir())


def test_custom_alias_exact_name_and_destination_model(collection, tmp_path):
    decks, writes = collection
    decks["Source::One"] = [note(1, "Oi", "こんにちは")]
    decks["Other deck"] = [note(2, "ありがとう", "Obrigado", "Custom")]
    config = tmp_path / "decks.json"
    config.write_text(json.dumps({"pt": "Source::One"}))
    assert run("--config", str(config), "--flip", "pt", "Other deck") == 0
    assert writes[0][0]["modelName"] == "Custom"
    assert writes[0][0]["deckName"] == "Other deck"


@pytest.mark.parametrize("confirm", ["", "y"])
def test_menu_previews_before_creating(collection, monkeypatch, confirm, capsys):
    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola")]
    answers = iter(["4", "1", "2", confirm])
    monkeypatch.setattr(sys, "argv", ["anki-insights"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    assert "1 to create" in capsys.readouterr().out
    assert bool(writes) == bool(confirm)


@pytest.mark.parametrize(
    "pair",
    [
        ("en", "🇦🇺"),
        ("en", "missing"),
        ("en", "es", "--compare"),
        ("en", "es", "--deck", "all"),
        ("en", "es", "--compare-en", "words"),
    ],
)
def test_invalid_flip_never_writes(collection, pair):
    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola")]
    assert run("--flip", *pair) == 1
    assert not writes


def test_bad_field_stops_before_writing(collection):
    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola"), note(2, "Bye", "Adiós")]
    del decks["🇦🇺"][1]["fields"]["Back"]
    assert run("--flip", "en", "es") == 1
    assert not writes


def test_flip_batches_and_deduplicates_across_batches(collection):
    decks, writes = collection
    decks["🇦🇺"] = [note(i, str(i), f"phrase {i}") for i in range(501)]
    decks["🇦🇺"].append(note(501, "repeated", "phrase 0"))
    assert run("--flip", "en", "es") == 0
    assert [len(group) for group in writes] == [500, 1]
    assert run("--flip", "en", "es") == 0
    assert len(writes) == 2


def test_partial_failure_is_reported(collection, monkeypatch):
    decks, _ = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola"), note(2, "Bye", "Adiós")]
    plan = plan_flip("🇦🇺", "🇪🇸")
    monkeypatch.setattr(anki, "call", lambda action, **params: [101, None])
    with pytest.raises(anki.AnkiError, match="confirmed 1 of 2"):
        plan.apply()


def test_exact_deck_read_ignores_children_and_sorts_notes(monkeypatch):
    def call(action, **params):
        if action == "findCards":
            return [10, 11, 12, 13]
        if action == "getDecks":
            return {"A": [10, 12, 13], "A::B": [11]}
        if action == "cardsToNotes":
            assert params["cards"] == [10, 12, 13]
            return [2, 1]
        assert action == "notesInfo"
        assert params["notes"] == [1, 2]
        return [{"noteId": 2, "cards": [10, 13]}, {"noteId": 1, "cards": [12]}]

    monkeypatch.setattr(anki, "call", call)
    assert [n["noteId"] for n in anki.notes_in_deck("A")] == [1, 2]


def test_incomplete_destination_read_aborts_before_creating(monkeypatch):
    responses = {
        "deckNames": ["A", "B"],
        "findCards": [10, 11],
        "getDecks": {"B": [10, 11]},
        "cardsToNotes": [1],
        "notesInfo": [dict(note(1, "Hello", "Hola"), cards=[10])],
    }
    monkeypatch.setattr(anki, "call", lambda action, **params: responses[action])
    with pytest.raises(anki.AnkiError, match="Incomplete note data for B"):
        plan_flip("A", "B")


def test_full_workflow_flips_before_tagging_and_previews_same_results(
    tmp_path, monkeypatch, capsys
):
    from anki_insights.workflows import TAG

    def clean(nid, front, back):
        return dict(note(nid, front, back), tags=[])

    decks = {
        "English": [
            clean(1, "I go", "Yo voy"),
            clean(2, "Sit down", "Siéntate ahora"),
            clean(3, "Go now", "Voy ahora"),
        ],
        "Spanish": [note(4, "yo voy", "I go"), clean(5, "Ahora mismo", "I go now")],
        "🇮🇩": [clean(6, "Saya", "I")],
        "🇨🇳": [clean(7, "你好", "Hello")],
        "🇷🇺": [clean(8, "Привет", "Hello")],
    }
    decks["🇨🇳"][0]["fields"]["Pinyin"] = {"value": "ni2 hao3"}
    writes = []

    def call(action, **params):
        if action == "deckNames":
            return list(decks)
        if action == "modelFieldNames":
            return ["Front", "Back"]
        if action == "modelTemplates":
            return {"Card 1": {}}
        writes.append(action)
        if action == "addNotes":
            ids = []
            for new in params["notes"]:
                nid = 100 + sum(map(len, decks.values()))
                fields = new["fields"]
                decks[new["deckName"]].append(
                    clean(nid, fields["Front"], fields["Back"])
                )
                ids.append(nid)
            return ids
        assert action in {"addTags", "removeTags"} and params["tags"] == TAG
        for nid in params["notes"]:
            tags = next(
                n["tags"] for deck in decks.values() for n in deck if n["noteId"] == nid
            )
            if action == "addTags":
                tags.append(TAG)
            else:
                tags.remove(TAG)

    monkeypatch.setattr(anki, "call", call)
    monkeypatch.setattr(anki, "iter_notes_in_deck", decks.__getitem__)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "decks.json").write_text(json.dumps({"en": "English", "es": "Spanish"}))
    (tmp_path / "list.txt").write_text("ahora\nsiéntate\nir\nmañana\n")
    args = ("--config", "decks.json", "--compare-es", "list.txt")
    assert run(*args, "--dry-run") == 0
    preview = capsys.readouterr().out
    assert "English → Spanish: 2 to create" in preview
    assert "Spanish → English: 1 to create" in preview
    assert "1 missing words" in preview
    assert preview.count("Duplicate notes after changes: 1 ") == 2
    assert not writes and not (tmp_path / "vocabulary").exists()

    assert run(*args) == 0
    assert writes == ["addNotes", "addNotes", "addTags", "addTags", "removeTags"]
    assert decks["English"][-1]["tags"] == [TAG]
    assert decks["Spanish"][-1]["tags"] == [TAG]
    assert not decks["Spanish"][0]["tags"]
    assert (tmp_path / "vocabulary/es_words.txt").read_text().splitlines() == [
        "ahora",
        "mismo",
        "siéntate",
        "voy",
        "yo",
    ]
    assert (tmp_path / "vocabulary/ru_words.txt").read_text() == "привет\n"
    assert (tmp_path / "vocabulary/es_missing.txt").read_text() == "mañana\n"
    writes.clear()
    assert run(*args) == 0
    assert not writes


def test_sync_validates_reverse_before_any_write(collection):
    from anki_insights.flip import sync_pair

    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola")]
    decks["🇪🇸"] = [note(2, "Gracias", "Thanks")]
    del decks["🇪🇸"][0]["fields"]["Back"]
    with pytest.raises(ValueError, match="missing field Back"):
        sync_pair("🇦🇺", "🇪🇸", False)
    assert not writes


def test_failed_sync_skips_pair_and_continues_other_decks(
    collection, monkeypatch, capsys
):
    decks, writes = collection
    del decks["🇪🇸"]
    decks["🇮🇩"] = [note(3, "Aku", "I")]
    decks["🇨🇳"] = [note(4, "你好", "Hello")]
    decks["🇷🇺"] = [note(5, "Привет", "Hello")]
    decks["🇨🇳"][0]["fields"]["Pinyin"] = {"value": "ni2 hao3"}
    assert run("--dry-run") == 1
    output = capsys.readouterr()
    assert "skipping English and Spanish" in output.err
    assert all(name in output.out for name in ("Indonesian", "Mandarin", "Russian"))
    assert "English (" not in output.out and "Spanish (" not in output.out
    assert not writes


def test_missing_spanish_list_stops_before_sync(tmp_path, capsys):
    assert run("--compare-es", str(tmp_path / "absent.txt")) == 1
    assert "Word list not found" in capsys.readouterr().err


@pytest.mark.parametrize("response", [None, [True, 12], [12, 12], [12], [12, -1]])
def test_bad_add_response_cannot_supply_tag_targets(collection, monkeypatch, response):
    decks, _ = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola"), note(2, "Bye", "Adiós")]
    plan = plan_flip("🇦🇺", "🇪🇸")
    monkeypatch.setattr(anki, "call", lambda action, **params: response)
    with pytest.raises(anki.AnkiError):
        plan.apply()


@pytest.mark.parametrize(
    ("action", "invalid"),
    [
        ("findCards", None),
        ("getDecks", {"A": [10], "B": [10]}),
        ("cardsToNotes", [True]),
        ("notesInfo", [None]),
        ("notesInfo", [{"noteId": 1, "cards": []}]),
        ("notesInfo", [{"noteId": 1, "cards": [10, 10]}]),
    ],
)
def test_malformed_deck_snapshot_is_rejected(monkeypatch, action, invalid):
    responses = {
        "findCards": [10],
        "getDecks": {"A": [10]},
        "cardsToNotes": [1],
        "notesInfo": [{"noteId": 1, "cards": [10]}],
    }
    responses[action] = invalid
    monkeypatch.setattr(anki, "call", lambda name, **kwargs: responses[name])
    with pytest.raises(anki.AnkiError):
        anki.notes_in_deck("A")


def test_sync_refuses_to_tag_a_previously_existing_note(collection, monkeypatch):
    from anki_insights.flip import sync_pair

    decks, _ = collection
    decks["🇦🇺"] = [note(50, "Hello", "Hola")]
    original = anki.call

    def call(action, **params):
        if action == "addNotes":
            return [50]
        return original(action, **params)

    monkeypatch.setattr(anki, "call", call)
    with pytest.raises(anki.AnkiError, match="existing note ID"):
        sync_pair("🇦🇺", "🇪🇸", False)


def test_sync_rejects_malformed_tags_before_creating_notes(collection):
    from anki_insights.flip import sync_pair

    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola")]
    decks["🇦🇺"][0]["tags"] = "foundation"
    with pytest.raises(anki.AnkiError, match="Invalid tags"):
        sync_pair("🇦🇺", "🇪🇸", False)
    assert not writes


@pytest.mark.parametrize(
    "existing,matched,valid",
    [
        ({"Basic": 42}, [2, 3], True),
        ({"Basic": 42}, [2], False),
        ({"Basic": 42, "Basic-a58f3": 43}, [2, 3], False),
        ({"Basic": True}, [2, 3], False),
    ],
)
def test_export_alias_requires_confirmed_model_for_every_note(
    collection, monkeypatch, existing, matched, valid
):
    decks, writes = collection
    decks["🇦🇺"] = [note(1, "Hello", "Hola")]
    decks["🇪🇸"] = [note(2, "A", "B", "Basic-a58f3"), note(3, "C", "D", "Basic-a58f3")]
    call = anki.call

    def read(action, **params):
        if action == "modelFieldNames" and params["modelName"] == "Basic-a58f3":
            raise anki.AnkiError("modelFieldNames: model was not found: Basic-a58f3")
        if action == "modelNamesAndIds":
            return existing
        if action == "findNotes":
            assert params["query"] == 'deck:"🇪🇸" mid:42'
            return matched
        return call(action, **params)

    monkeypatch.setattr(anki, "call", read)
    if valid:
        assert plan_flip("🇦🇺", "🇪🇸").model == "Basic"
    else:
        with pytest.raises(anki.AnkiError, match="model was not found"):
            plan_flip("🇦🇺", "🇪🇸")
    assert not writes
