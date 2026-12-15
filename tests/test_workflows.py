from pathlib import Path

import pytest

from anki_insights import workflows
from anki_insights.pinyin import PinyinConverter


def note(id, front, tags=(), pinyin=""):
    return {
        "noteId": id,
        "tags": list(tags),
        "fields": {
            "Front": {"value": front},
            "Back": {"value": "translation"},
            "Pinyin": {"value": pinyin},
        },
    }


def test_coverage_tags_and_exports_are_recomputed(tmp_path, monkeypatch):
    notes = [
        note(3, "Hello cat", ["!DUPLICATED"]),
        note(1, "Hello, world!"),
        note(2, "HELLO world", []),
        note(4, "<br>"),
    ]
    calls = []
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    source = tmp_path / "source.txt"
    source.write_text("HELLO\ncat\ndog\n", encoding="utf-8")
    result = workflows.process("English", "en", tmp_path, compare_file=source)
    assert calls == [
        ("addTags", {"notes": [2], "tags": "!DUPLICATED"}),
        ("removeTags", {"notes": [3], "tags": "!DUPLICATED"}),
    ]
    assert (tmp_path / "en_words.txt").read_text() == "cat\nhello\nworld\n"
    assert (tmp_path / "en_missing.txt").read_text() == "dog\n"
    assert len(result["problems"]) == 1
    assert result["duplicates"] == 1


def test_pinyin_preview_and_regeneration(tmp_path, monkeypatch):
    monkeypatch.setattr(
        workflows.anki,
        "notes_in_deck",
        lambda deck: [note(1, "我很好"), note(2, "你好", pinyin="manual")],
    )
    calls = []
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    result = workflows.process("Mandarin", "zh", tmp_path, dry_run=True)
    assert result["pinyin"] == 2 and not calls and not list(Path(tmp_path).iterdir())
    assert result["pinyin_ready"] == 2
    workflows.process("Mandarin", "zh", tmp_path)
    assert [
        (action, params["note"]["fields"]["Pinyin"])
        for action, params in calls
        if action == "updateNoteFields"
    ] == [("updateNoteFields", "wo2 hen2 hao3"), ("updateNoteFields", "ni2 hao3")]


@pytest.mark.parametrize(
    ("front", "expected"),
    [
        ("我很好", "wo2 hen2 hao3"),
        ("不是", "bu2 shi4"),
        ("一个", "yi2 ge4"),
        ("看一看", "kan4 yi5 kan4"),
        ("第一", "di4 yi1"),
        ("银行", "yin2 hang2"),
        ("没关系", "mei2 guan1 xi5"),
        ("对不起", "dui4 bu5 qi3"),
        ("你，好", "ni3 ， hao3"),
    ],
)
def test_spoken_pinyin(front, expected):
    assert PinyinConverter().convert(front) == expected


def test_shared_note_is_rejected(monkeypatch):
    from anki_insights import anki

    responses = {
        "findCards": [10],
        "cardsInfo": [{"cardId": 10, "note": 1, "deckName": "A"}],
        "notesInfo": [{"noteId": 1, "cards": [10, 11]}],
    }
    monkeypatch.setattr(anki, "call", lambda action, **params: responses[action])
    with pytest.raises(anki.AnkiError, match="cards outside"):
        anki.notes_in_deck("A")


def test_stale_pinyin_is_cleared_if_front_cannot_be_read(tmp_path, monkeypatch):
    notes = [note(1, "<br>", pinyin="ni3 hao3"), note(2, "hello", pinyin="ni3")]
    calls = []
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    result = workflows.process("Mandarin", "zh", tmp_path)
    assert [
        params["note"]["fields"]["Pinyin"]
        for action, params in calls
        if action == "updateNoteFields"
    ] == ["", ""]
    assert any("no pinyin generated" in problem for problem in result["problems"])
    assert any("no Chinese characters" in problem for problem in result["problems"])
    assert result["pinyin_ready"] == 0


def test_summary_distinguishes_totals_and_preview_changes(monkeypatch, capsys):
    from anki_insights import cli

    result = {
        "notes": 3,
        "words": 4,
        "duplicates": 2,
        "tagged": 1,
        "untagged": 0,
        "pinyin": 1,
        "pinyin_ready": 3,
        "missing": None,
        "problems": [],
    }
    monkeypatch.setattr(cli, "process", lambda *args: result)
    assert cli.run(cli.parser().parse_args(["--dry-run"])) == 0
    output = capsys.readouterr().out
    assert "Duplicate notes after changes: 2 (1 to tag, 0 to untag)" in output
    assert output.count("Pinyin after changes: 3/3 notes (1 to update)") == 1


def test_compare_menu_uses_configured_paths_without_more_prompts(tmp_path, monkeypatch):
    import json
    import sys

    from anki_insights import cli

    paths = {"en": "english.txt", "id": "indonesian.txt", "zh": "mandarin.txt"}
    (tmp_path / "word-lists.json").write_text(json.dumps(paths), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["anki-insights"])
    prompts = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or "3")
    calls = []

    def process(*args):
        calls.append(args)
        return {
            "notes": 1,
            "words": 1,
            "duplicates": 0,
            "tagged": 0,
            "untagged": 0,
            "pinyin": 0,
            "pinyin_ready": 1,
            "missing": 1,
            "problems": [],
        }

    monkeypatch.setattr(cli, "process", process)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 0
    assert prompts == ["Choose [1-4]: "]
    assert [args[4] for args in calls] == [tmp_path / paths[lang] for lang in paths]
