"""Workflow contracts independent of the user's collection or configuration."""

import json
import shlex
import sys
from pathlib import Path

import pytest

from anki_insights import anki, cli, config
from anki_insights.languages import PROFILES
from anki_insights.languages.base import GeneratedField, Language

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def command(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["anki-insights", *args])
    try:
        cli.main()
    except SystemExit as exc:
        return exc.code
    return 0


def save(data, path="workflow.json"):
    Path(path).write_text(json.dumps(data), encoding="utf-8")


def note(nid, front, back="translation"):
    return {
        "noteId": nid,
        "modelName": "Basic",
        "fields": {"Front": {"value": front}, "Back": {"value": back}},
        "tags": [],
    }


def test_fresh_install_has_no_user_decks_or_automatic_flips(monkeypatch, capsys):
    workflow = config.load_workflow()
    assert not workflow.decks and not workflow.flip_pairs
    assert command(monkeypatch) == 1
    assert "--init" in capsys.readouterr().err
    assert command(monkeypatch, "--help") == 0
    assert "--compare-en" not in capsys.readouterr().out
    assert not list(Path.cwd().iterdir())


def test_setup_uses_only_chosen_decks_and_never_overwrites(monkeypatch):
    calls = []

    def read(action):
        calls.append(action)
        return ["Italian", "French", "Other"]

    monkeypatch.setattr(anki, "call", read)
    answers = iter(["2", "it", "", "1", "fr", "plain", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert command(monkeypatch, "--init") == 0
    original = Path("workflow.json").read_bytes()
    assert json.loads(original)["steps"] == list(config.DEFAULT_STEPS)
    workflow = config.load_workflow()
    assert list(workflow.decks) == ["it", "fr"]
    assert workflow.decks["it"].name == "Italian"
    assert not workflow.flip_pairs
    assert command(monkeypatch, "--init") == 1
    assert Path("workflow.json").read_bytes() == original
    assert calls == ["deckNames"]


def test_example_loads_from_any_directory():
    example = config.load_workflow(ROOT / "examples/five-decks.json")
    assert list(example.decks) == ["en", "es", "id", "zh", "ru"]
    assert not example.flip_pairs
    assert example.steps == config.STEPS
    sources = config.word_list_paths(example.word_lists)
    assert all(path.is_file() for path in sources.values())


def test_save_default_preserves_settings_and_rebases_word_lists(monkeypatch, capsys):
    source = Path("my configs/study.json")
    source.parent.mkdir()
    data = {
        "decks": {"travel": {"name": "Viajes", "profile": "es"}, "fr": "Français"},
        "aliases": {"old": "Archive"},
        "steps": ["export", "duplicates"],
        "flip_pairs": [["fr", "travel"]],
        "word_lists": "../lists.json",
    }
    save(data, source)
    original = source.read_bytes()
    assert command(monkeypatch, "--config", str(source), "--save-default") == 0
    assert source.read_bytes() == original
    assert json.loads(Path("workflow.json").read_text()) == dict(
        data,
        word_lists="lists.json",
        steps=["export_vocabulary", "update_duplicate_tags"],
    )
    workflow = config.load_workflow()
    assert list(workflow.decks) == ["travel", "fr"]
    assert workflow.word_lists == Path.cwd() / "lists.json"
    output = capsys.readouterr().out
    assert workflow.description() in output
    assert output.splitlines()[-1] == "anki-insights --dry-run"
    assert not Path("vocabulary").exists()


def test_selected_config_menu_can_save_a_flat_map(monkeypatch, capsys):
    save({"fr": "French", "it": "Italian"}, "names.json")
    monkeypatch.setattr("builtins.input", lambda _: "6")
    assert command(monkeypatch, "--config", "names.json", "--menu") == 0
    assert "Save selected config" in capsys.readouterr().out
    workflow = config.load_workflow()
    assert list(workflow.decks) == ["fr", "it"]
    assert not workflow.flip_pairs


def test_first_run_can_import_an_existing_file_or_cancel(monkeypatch):
    example = ROOT / "examples/five-decks.json"
    answers = iter(["", str(example)])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    assert command(monkeypatch) == 0
    assert not Path("workflow.json").exists()
    assert command(monkeypatch) == 0
    workflow = config.load_workflow()
    assert workflow.decks == config.load_workflow(example).decks
    assert not workflow.flip_pairs
    assert workflow.word_lists.resolve() == ROOT / "word-lists.json"


def test_save_default_never_overwrites_or_runs(monkeypatch, capsys):
    save({"decks": {"old": "Other"}})
    original = Path("workflow.json").read_bytes()
    save({"decks": {"fr": "French"}}, "new.json")
    assert command(monkeypatch, "--config", "new.json", "--save-default") == 1
    assert "already exists" in capsys.readouterr().err
    assert Path("workflow.json").read_bytes() == original


def test_menu_identifies_active_file_after_source_changes(monkeypatch, capsys):
    source = Path("study.json")
    decks = {"en": "English", "es": "Spanish"}
    save({"decks": decks, "flip_pairs": [["en", "es"]]}, source)
    assert command(monkeypatch, "--config", str(source), "--save-default") == 0
    assert "independent copy" in capsys.readouterr().out
    save({"decks": decks}, source)
    monkeypatch.setattr("builtins.input", lambda _: "5")
    assert command(monkeypatch, "--menu") == 0
    local = capsys.readouterr().out
    assert str(Path("workflow.json").resolve()) in local
    assert "English ↔ Spanish" in local
    assert command(monkeypatch, "--config", str(source), "--menu") == 0
    selected = capsys.readouterr().out
    assert str(source.resolve()) in selected
    assert "Automatic flipping is off" in selected


@pytest.mark.parametrize(
    "old, current",
    [
        ("duplicates", "update_duplicate_tags"),
        ("fields", "regenerate_note_fields"),
        ("export", "export_vocabulary"),
    ],
)
def test_legacy_and_current_steps_select_the_same_action(old, current):
    data = {"decks": {"zh": "Mandarin"}}
    for name in (old, current):
        assert config.parse_workflow(dict(data, steps=[name])).steps == {current}
    with pytest.raises(config.ConfigError, match="Duplicate maintenance step"):
        config.parse_workflow(dict(data, steps=[old, current]))


def test_menu_shows_active_actions_and_help_lists_all_steps(monkeypatch, capsys):
    save({"decks": {"zh": "Chinese"}, "steps": ["regenerate_note_fields"]})
    monkeypatch.setattr("builtins.input", lambda _: "5")
    assert command(monkeypatch) == 0
    menu = capsys.readouterr().out
    assert "regenerate Mandarin Pinyin from Front" in menu
    assert "update duplicate tags" not in menu and "export vocabulary" not in menu
    assert command(monkeypatch, "--help") == 0
    help_text = capsys.readouterr().out
    assert all(step in help_text for step in config.STEPS)
    save({"decks": {"fr": "French"}, "steps": ["regenerate_note_fields"]})
    assert command(monkeypatch) == 0
    assert "Maintenance: off" in capsys.readouterr().out


def test_save_default_requires_valid_source_and_no_run_options(monkeypatch):
    assert command(monkeypatch, "--save-default") == 1
    args = ("--config", "study.json", "--save-default")
    assert command(monkeypatch, *args) == 1
    save({"decks": {"fr": "French"}, "flip_pairs": [["fr", "es"]]}, "study.json")
    assert command(monkeypatch, *args) == 1
    save({"decks": {"fr": "French"}}, "study.json")
    assert command(monkeypatch, *args, "--dry-run") == 2
    assert command(monkeypatch, *args, "--init") == 2
    assert not Path("workflow.json").exists()


def test_setup_preview_command_reopens_the_new_workflow(monkeypatch, capsys):
    save({"decks": {"old": "Other"}})
    answers = iter(["1", "fr", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(anki, "call", lambda action: ["French"])
    path = "workflows/my study.json"
    assert command(monkeypatch, "--init", "--config", path) == 0
    preview = shlex.split(capsys.readouterr().out.splitlines()[-1])
    assert preview == ["anki-insights", "--config", path, "--dry-run"]
    monkeypatch.setattr(
        anki, "notes_in_deck", {"French": [note(1, "Bonjour")]}.__getitem__
    )
    assert command(monkeypatch, *preview[1:]) == 0
    assert not Path("vocabulary").exists()
    assert list(config.load_workflow().decks) == ["old"]


def test_empty_setup_path_cannot_create_a_local_workflow(monkeypatch):
    assert command(monkeypatch, "--init", "--config", "") == 1
    assert not Path("workflow.json").exists()


def test_add_remove_and_reuse_language_with_separate_exports(monkeypatch, capsys):
    save({"decks": {"old": "Never read"}})
    custom = {
        "decks": {
            "fr": "French",
            "beginner": {"profile": "ru", "name": "Russian 1"},
            "advanced": {"profile": "ru", "name": "Russian 2"},
        },
        "steps": ["export"],
    }
    save(custom, "other.json")
    collection = {
        "French": [note(1, "École écoles"), note(2, "École")],
        "Russian 1": [note(3, "Ма́ма")],
        "Russian 2": [note(4, "Мамы")],
    }
    monkeypatch.setattr(anki, "notes_in_deck", collection.__getitem__)
    Path("fr.txt").write_text("été\nécoles\nmaison\nété\n", encoding="utf-8")
    args = ("--config", "other.json")
    assert command(monkeypatch, *args, "--compare-fr", "fr.txt") == 0
    output = Path("vocabulary")
    assert (output / "fr_words.txt").read_text() == "école\nécoles\n"
    assert (output / "fr_missing.txt").read_text() == "été\nmaison\n"
    assert (output / "beginner_words.txt").read_text() == "мама\n"
    assert (output / "advanced_words.txt").read_text() == "мамы\n"
    assert "Duplicate notes" not in capsys.readouterr().out
    del custom["decks"]["fr"], collection["French"]
    save(custom, "other.json")
    assert command(monkeypatch, *args, "--help") == 0
    help_text = capsys.readouterr().out
    assert "--compare-fr" not in help_text and "--compare-beginner" in help_text
    assert command(monkeypatch, *args, "--dry-run") == 0
    assert (output / "fr_words.txt").exists()


def test_single_deck_lists_and_menu_are_scoped(monkeypatch, capsys):
    Path("config").mkdir()
    save(
        {"decks": {"it": "Italian", "fr": "French"}, "word_lists": "lists.json"},
        "config/custom.json",
    )
    save({"it": "target.txt", "unused": "missing.txt"}, "config/lists.json")
    Path("config/target.txt").write_text("casa\nlibro")
    monkeypatch.setattr(
        anki, "notes_in_deck", {"Italian": [note(1, "Casa")]}.__getitem__
    )
    args = ("--config", "config/custom.json")
    assert command(monkeypatch, *args, "--compare", "--deck", "it") == 0
    assert Path("vocabulary/it_missing.txt").read_text() == "libro\n"
    assert command(monkeypatch, *args, "--compare") == 1
    assert "Missing word-list path for fr" in capsys.readouterr().err
    monkeypatch.setattr("builtins.input", lambda _: "5")
    assert command(monkeypatch, *args, "--menu") == 0
    assert "Automatic flipping is off" in capsys.readouterr().out


@pytest.mark.parametrize(
    "data",
    [
        {"decks": {}},
        {"decks": {"../bad": "Example"}},
        {"decks": {"all": "Example"}},
        {"decks": {"a": "Example", "b": "Example"}},
        {"decks": {"a": {"name": "Example", "profile": "typo"}}},
        {"decks": {"a": "A"}, "aliases": {"a": "B"}},
        {"decks": {"a": "A"}, "steps": ["typo"]},
        {"decks": {"a": "A"}, "steps": ["fields", "fields"]},
        {"decks": {"a": "A"}, "flip_pairs": [["a", "missing"]]},
        {"decks": {"a": "A"}, "flip_pairs": [["a", "a"]]},
        {
            "decks": {"a": "A", "b": "B", "c": "C"},
            "flip_pairs": [["a", "b"], ["b", "c"]],
        },
        {"decks": {"a": "A"}, "flip_pair": []},
    ],
)
def test_bad_workflows_stop_before_anki(monkeypatch, data):
    save(data)
    assert command(monkeypatch, "--deck", "all") == 1


def test_duplicate_json_keys_and_output_collision_stop_before_anki(monkeypatch):
    Path("workflow.json").write_text('{"decks":{"fr":"A","fr":"B"}}')
    assert command(monkeypatch, "--dry-run") == 1
    save({"decks": {"fr": "French"}}, "fr_words.txt")
    assert command(monkeypatch, "--config", "fr_words.txt", "--output", ".") == 1


def test_disable_fields_and_export_keeps_written_only_tags(monkeypatch):
    save({"decks": {"custom": "My deck"}, "steps": ["duplicates"]})

    class Custom(Language):
        generated_field = GeneratedField("NewField", lambda: str.upper)

        def comparison_forms(self, fronts, written, targets):
            return {"other"}

    monkeypatch.setitem(PROFILES, "custom", Custom())
    notes = [note(2, "maisons"), note(1, "maison"), note(3, "maisons")]
    monkeypatch.setattr(anki, "notes_in_deck", lambda _: notes)
    writes = []
    monkeypatch.setattr(
        anki, "call", lambda action, **params: writes.append((action, params))
    )
    assert command(monkeypatch, "--deck", "custom") == 0
    assert writes == [("addTags", {"notes": [3], "tags": "!DUPLICATED"})]
    assert not Path("vocabulary").exists()


def test_missing_optional_dependency_stops_before_flip(monkeypatch, capsys):
    save({"decks": {"a": "A", "b": "B", "zh": "Mandarin"}, "flip_pairs": [["a", "b"]]})
    monkeypatch.setattr("anki_insights.languages.base.find_spec", lambda _: None)
    assert command(monkeypatch, "--deck", "all") == 1
    assert ".[zh]" in capsys.readouterr().err


def test_independent_pairs_and_one_failed_pair(monkeypatch, capsys):
    save(
        {
            "decks": {"a": "A", "b": "B", "c": "C", "d": "D", "e": "E", "f": "F"},
            "flip_pairs": [["a", "b"], ["c", "d"], ["e", "f"]],
            "steps": ["export"],
        }
    )
    decks = {
        "A": [note(1, "Bonjour", "Buongiorno")],
        "B": [],
        "C": [],
        "E": [],
        "F": [note(2, "Olá", "Salut")],
    }
    writes = []

    def call(action, **params):
        if action == "deckNames":
            return list(decks)
        if action == "modelFieldNames":
            return ["Front", "Back"]
        if action == "modelTemplates":
            return {"Card": {}}
        assert action == "addNotes"
        (item,) = params["notes"]
        writes.append(item["deckName"])
        return [100 + len(writes)]

    monkeypatch.setattr(anki, "call", call)
    monkeypatch.setattr(anki, "iter_notes_in_deck", decks.__getitem__)
    assert command(monkeypatch, "--dry-run") == 1
    assert "skipping c and d" in capsys.readouterr().err
    assert not writes and not Path("vocabulary").exists()
    assert command(monkeypatch, "--deck", "all") == 1
    assert writes == ["B", "E"]
    assert Path("vocabulary/b_words.txt").read_text() == "buongiorno\n"
    assert Path("vocabulary/e_words.txt").read_text() == "salut\n"
    assert not Path("vocabulary/c_words.txt").exists()
    assert command(monkeypatch, "--deck", "a") == 0
    assert writes == ["B", "E"]


def test_new_profile_and_generated_field_on_flipped_notes(monkeypatch, capsys):
    class Demo(Language):
        name = "Demo"
        default_model = "My model"
        generated_field = GeneratedField("Reading", lambda: str.upper)

        def split(self, text):
            return list(text.lower())

    monkeypatch.setitem(PROFILES, "demo", Demo())
    save(
        {
            "decks": {"a": "A", "b": {"name": "B", "profile": "demo"}},
            "flip_pairs": [["a", "b"]],
        }
    )
    decks = {"A": [note(1, "Hi", "XYZ")], "B": []}
    writes = []
    fields = ["Front", "Back"]

    def call(action, **params):
        if action == "deckNames":
            return list(decks)
        if action == "modelFieldNames":
            assert params["modelName"] == "My model"
            return fields
        if action == "modelTemplates":
            return {"Card": {}}
        writes.append((action, params))
        return [42]

    monkeypatch.setattr(anki, "call", call)
    monkeypatch.setattr(anki, "iter_notes_in_deck", decks.__getitem__)
    assert command(monkeypatch, "--deck", "all") == 1
    assert "needs a Reading field" in capsys.readouterr().err
    fields.append("Reading")
    assert command(monkeypatch, "--dry-run") == 0
    assert "Reading after changes: 1/1" in capsys.readouterr().out
    assert not writes
    assert command(monkeypatch, "--deck", "all") == 0
    assert writes[0][0] == "addNotes"
    assert writes[1] == (
        "updateNoteFields",
        {"note": {"id": 42, "fields": {"Reading": "XYZ"}}},
    )
    assert Path("vocabulary/b_words.txt").read_text() == "x\ny\nz\n"


def test_unpaired_workflow_can_disable_all_maintenance(monkeypatch, capsys):
    save({"decks": {"fr": "French"}, "steps": []})
    assert command(monkeypatch, "--deck", "all") == 0
    assert not Path("vocabulary").exists()
    Path("words.txt").write_text("lune\nsoleil\n")
    monkeypatch.setattr(
        anki, "notes_in_deck", {"French": [note(1, "Soleil")]}.__getitem__
    )
    assert command(monkeypatch, "--compare-fr", "words.txt") == 0
    assert "1/2 covered (50.00%)" in capsys.readouterr().out
    assert Path("vocabulary/fr_missing.txt").read_text() == "lune\n"
    assert not Path("vocabulary/fr_words.txt").exists()


def test_reports_cannot_overwrite_each_other(monkeypatch, capsys):
    save({"decks": {"a": "First", "b": "Second"}})
    Path("a_words.txt").write_text("unchanged")
    Path("b_words.txt").hardlink_to("a_words.txt")
    assert command(monkeypatch, "--output", ".") == 1
    assert "same file" in capsys.readouterr().err
    assert Path("a_words.txt").read_text() == "unchanged"


def test_disabled_steps_do_not_require_unused_paths_or_decks(monkeypatch):
    save({"decks": {"de": "German"}, "steps": ["fields"]})
    Path("existing-file").touch()
    assert command(monkeypatch, "--output", "existing-file") == 0


@pytest.mark.parametrize(
    ("code", "first", "second"),
    [
        ("hi", "किताब", "किताबें"),
        ("ar", "عَلَم", "عِلْم"),
        ("fa", "می‌روم", "میروم"),
        ("tr", "İstanbul", "Istanbul"),
    ],
)
def test_combining_marks_stay_with_words_in_all_stages(
    monkeypatch, code, first, second
):
    save({"decks": {code: "Practice"}})
    notes = [note(1, first), note(2, second), note(3, f"<b>{first}</b>")]
    monkeypatch.setattr(anki, "notes_in_deck", lambda _: notes)
    writes = []
    monkeypatch.setattr(
        anki, "call", lambda action, **params: writes.append((action, params))
    )
    Path("list.txt").write_text(f"{first}\n{second}\nthird\n", encoding="utf-8")
    assert command(monkeypatch, f"--compare-{code}", "list.txt") == 0
    assert writes == [("addTags", {"notes": [3], "tags": "!DUPLICATED"})]
    output = Path("vocabulary")
    assert (output / f"{code}_words.txt").read_text(
        encoding="utf-8"
    ).splitlines() == sorted([first.casefold(), second.casefold()])
    assert (output / f"{code}_missing.txt").read_text(encoding="utf-8") == "third\n"


@pytest.mark.parametrize(
    "args",
    [
        ("--config", ""),
        ("--output", ""),
        ("--word-lists", "lists.json"),
        ("--compare", "--word-lists", ""),
        ("--flip", "fr", "it", "--word-lists", "lists.json"),
    ],
)
def test_invalid_options_cannot_trigger_local_workflow(monkeypatch, args):
    save({"decks": {"fr": "French", "it": "Italian"}, "flip_pairs": [["fr", "it"]]})
    assert command(monkeypatch, *args) == 1
    assert not Path("vocabulary").exists()


def test_broken_note_data_is_isolated_to_its_deck(monkeypatch, capsys):
    save({"decks": {"a": "Bad", "b": "Good"}})
    broken = note(1, "wrong")
    broken["fields"]["Front"] = {}
    monkeypatch.setattr(
        anki, "notes_in_deck", {"Bad": [broken], "Good": [note(2, "Hello")]}.__getitem__
    )
    assert command(monkeypatch, "--deck", "all") == 1
    assert "Invalid Front" in capsys.readouterr().err
    assert not Path("vocabulary/a_words.txt").exists()
    assert Path("vocabulary/b_words.txt").read_text() == "hello\n"


@pytest.mark.parametrize("compare_args", [[], ["--compare-fr", "override.txt"]])
def test_export_protects_configured_but_unused_lists(monkeypatch, compare_args):
    save({"decks": {"fr": "French"}, "word_lists": "lists.json"})
    save({"fr": "fr_words.txt"}, "lists.json")
    Path("fr_words.txt").write_text("curated source")
    Path("override.txt").write_text("other")
    assert command(monkeypatch, "--output", ".", *compare_args) == 1
    assert Path("fr_words.txt").read_text() == "curated source"


def test_unavailable_optional_list_map_does_not_block_export(monkeypatch):
    save({"decks": {"fr": "French"}, "word_lists": "missing.json"})
    monkeypatch.setattr(anki, "notes_in_deck", lambda _: [note(1, "Bonjour")])
    assert command(monkeypatch, "--deck", "fr") == 0
    assert Path("vocabulary/fr_words.txt").read_text() == "bonjour\n"


def test_frequency_example_import_preserves_preferences_and_list_paths(monkeypatch):
    example = ROOT / "examples/frequent-words.json"
    assert command(monkeypatch, "--config", str(example), "--save-default") == 0
    workflow = config.load_workflow()
    assert workflow.steps == {config.MINIMIZE}
    assert not workflow.flip_pairs
    assert workflow.frequency_selection.language_variants == {
        "en": "en-AU",
        "es": "es-MX",
    }
    sources, _ = config.resolve_lists(workflow, list(workflow.decks), {}, False, None)
    assert set(sources) == {"en", "es", "zh", "ru", "id"}
    assert all(path.is_file() for path in sources.values())


@pytest.mark.parametrize("choice", ["1", "2"])
def test_menu_uses_overridden_list_for_minimization(choice, monkeypatch, capsys):
    save(
        {
            "decks": {"fr": "French"},
            "steps": [config.MINIMIZE],
            "word_lists": "missing.json",
        }
    )
    save({"fr": "words.txt"}, "other.json")
    Path("words.txt").write_text("salut\n")
    monkeypatch.setattr(anki, "iter_notes_in_deck", lambda _: iter([note(1, "Salut")]))
    monkeypatch.setattr("builtins.input", lambda _: choice)
    assert command(monkeypatch, "--menu", "--word-lists", "other.json") == 0
    assert "1/1 covered" in capsys.readouterr().out
    assert Path("vocabulary/fr_frequency.jsonl").exists() == (choice == "1")


def test_menu_can_preview_alternate_comparisons(monkeypatch, capsys):
    save({"decks": {"fr": "French"}})
    save({"fr": "words.txt"}, "other.json")
    Path("words.txt").write_text("bonjour\nsalut\n")
    monkeypatch.setattr(anki, "notes_in_deck", lambda _: [note(1, "Salut")])
    monkeypatch.setattr("builtins.input", lambda _: "2")
    assert command(monkeypatch, "--menu", "--word-lists", "other.json") == 0
    assert "1 missing" in capsys.readouterr().out
    assert not Path("vocabulary").exists()


@pytest.mark.parametrize("error,code", [(EOFError, 1), (KeyboardInterrupt, 130)])
def test_menu_interruption_is_handled(monkeypatch, capsys, error, code):
    save({"decks": {"fr": "French"}})

    def cancel(prompt):
        raise error()

    monkeypatch.setattr("builtins.input", cancel)
    assert command(monkeypatch, "--menu") == code
    assert "preview" in capsys.readouterr().err.lower()
    assert not Path("vocabulary").exists()


@pytest.mark.parametrize("exists", [True, False])
def test_distinguish_empty_deck_from_missing_deck(monkeypatch, capsys, exists):
    save({"decks": {"fr": "French"}})
    Path("words").write_text("salut\n")
    output = Path("vocabulary")
    output.mkdir()
    report = output / "fr_missing.txt"
    report.write_text("original\n")

    def read(action, **params):
        assert action in {"findCards", "deckNames"}
        return ["French"] if action == "deckNames" and exists else []

    monkeypatch.setattr(anki, "call", read)
    status = command(monkeypatch, "--compare-fr", "words")
    messages = capsys.readouterr()
    if exists:
        assert (
            status == 0 and "Empty deck" in messages.out and "1 missing" in messages.out
        )
    else:
        assert status == 1 and "does not exist" in messages.err
    assert report.read_text() == "original\n"
    assert not (output / "fr_words.txt").exists()


def test_general_help_remains_available_with_malformed_config(monkeypatch, capsys):
    Path("workflow.json").write_text('{\n  "decks": }')
    assert command(monkeypatch, "--help") == 0
    captured = capsys.readouterr()
    assert "--init" in captured.out
    assert "workflow.json at line 2" in captured.err
    assert command(monkeypatch, "--dry-run") == 1
    assert "workflow.json at line 2" in capsys.readouterr().err
