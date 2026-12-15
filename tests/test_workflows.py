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


def test_english_phrases_use_individual_written_words(tmp_path, monkeypatch):
    notes = [
        note(1, "Get ready"),
        note(2, "Go out"),
        note(3, "Get out"),
        note(4, "Get out"),
    ]
    calls = []
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    workflows.process("English", "en", tmp_path)
    assert calls == [("addTags", {"notes": [3, 4], "tags": "!DUPLICATED"})]
    assert set((tmp_path / "en_words.txt").read_text().splitlines()) == {
        "get",
        "go",
        "out",
        "ready",
    }
    assert workflows.tokens("Come came get out", "en") == {"come", "came", "get", "out"}
    source = tmp_path / "words.txt"
    source.write_text("get out\ncome\ncame\n", encoding="utf-8")
    assert workflows.compare(source, "en") == {"get", "out", "come"}


def test_english_source_contains_bare_words():
    source = (
        Path(__file__).resolve().parents[1] / "data/english/sources/frequent_words.txt"
    )
    entries = source.read_text(encoding="utf-8").splitlines()
    assert entries == sorted(set(entries))
    assert all(workflows.tokens(entry, "en") == {entry} for entry in entries)
    assert workflows.compare(source, "en") == set(entries)
    assert {"allow", "action", "come", "be", "person", "australian", "wound"} <= set(
        entries
    )
    assert not {"allowed", "actions", "came", "was", "went", "people"} & set(entries)


def test_english_comparison_lemmatizes_without_changing_duplicates(
    tmp_path, monkeypatch
):
    notes = [
        note(1, "They allowed many actions"),
        note(2, "They allow one action"),
        note(3, "People are paying taxes"),
    ]
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    calls = []
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    source = tmp_path / "source.txt"
    source.write_text("allowed\nactions\npeople\nbe\ntax\nbooks\n", encoding="utf-8")
    result = workflows.process("English", "en", tmp_path, compare_file=source)
    assert result["missing"] == 1
    assert (tmp_path / "en_missing.txt").read_text() == "book\n"
    assert {"allow", "allowed", "action", "actions"} <= set(
        (tmp_path / "en_words.txt").read_text().splitlines()
    )
    assert not calls


def test_english_comparison_uses_context_and_expands_contractions(
    tmp_path, monkeypatch
):
    notes = [note(1, "I'm ashamed I can't see the saw")]
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    source = tmp_path / "source.txt"
    source.write_text("be\nashamed\ncan\nnot\nsee\nsaw\n", encoding="utf-8")
    result = workflows.process(
        "English", "en", tmp_path, dry_run=True, compare_file=source
    )
    assert result["missing"] == 0


def test_indonesian_comparison_uses_lemmas_without_changing_written_words(
    tmp_path, monkeypatch
):
    notes = [
        note(1, "Aku membaca buku"),
        note(2, "Aku baca buku"),
        note(3, "Anak-anak makan makanan"),
    ]
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    calls = []
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    source = tmp_path / "source.txt"
    source.write_text("dibaca\nanak\nmakan\nmakanan\nkebijakan\n", encoding="utf-8")
    result = workflows.process("Indonesian", "id", tmp_path, compare_file=source)
    assert result["missing"] == 1
    assert (tmp_path / "id_missing.txt").read_text() == "kebijakan\n"
    assert {"membaca", "baca", "anak-anak"} <= set(
        (tmp_path / "id_words.txt").read_text().splitlines()
    )
    assert not calls


def test_indonesian_lemmas_preserve_distinct_words_and_lexicalized_repetition():
    from anki_insights.tokenizers import indonesian_lemmas_many

    examples = {
        "memakan": "makan",
        "dimakan": "makan",
        "makanannya": "makanan",
        "membaca": "baca",
        "dibaca": "baca",
        "anak-anak": "anak",
        "orang-orang": "orang",
        "buku-buku": "buku",
        "mata-mata": "mata-mata",
        "kupu-kupu": "kupu-kupu",
        "masing-masing": "masing-masing",
        "menarik": "menarik",
        "tarik": "tarik",
        "kebijakan": "kebijakan",
        "bijak": "bijak",
        "pekerjaan": "pekerjaan",
        "kerja": "kerja",
        "tujuannya": "tujuan",
        "rumahnya": "rumah",
        "pohon": "pohon",
        "makkah": "makkah",
        "membuat": "membuat",
        "dibuat": "membuat",
        "mengaku": "mengaku",
        "aku": "aku",
        "mengalami": "mengalami",
        "alami": "alami",
        "seputar": "seputar",
        "menentang": "menentang",
        "ditentang": "menentang",
        "memengaruhi": "memengaruhi",
        "mempengaruhi": "memengaruhi",
        "dipengaruhi": "memengaruhi",
        "jalan-jalan": "jalan-jalan",
        "kaki-kaki": "kaki-kaki",
        "bisa-bisa": "bisa-bisa",
        "biasa-biasa": "biasa-biasa",
        "nggak": "enggak",
        "ngak": "enggak",
        "tapi": "tetapi",
        "kecil-kecil": "kecil",
        "menetapi": "menetapi",
    }
    assert [next(iter(result)) for result in indonesian_lemmas_many(examples)] == list(
        examples.values()
    )


def test_indonesian_source_contains_unique_bare_tokens():
    source = (
        Path(__file__).resolve().parents[1]
        / "data/indonesian/sources/frequent_words.txt"
    )
    entries = source.read_text(encoding="utf-8").splitlines()
    assert len(entries) == len(set(entries))
    assert all(workflows.tokens(entry, "id") == {entry} for entry in entries)
    assert workflows.compare(source, "id") == entries
    assert "masing-masing" in entries and "masing" not in entries
    assert {"mengaku", "aku", "makanan", "makan", "enggak"} <= set(entries)
    assert not {"anak-anak", "buku-buku", "nggak", "ngak"} & set(entries)


def test_indonesian_missing_report_follows_source_order(tmp_path, monkeypatch):
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: [note(1, "buku")])
    source = tmp_path / "source.txt"
    source.write_text("zaitun\nbuku\nanak-anak\n", encoding="utf-8")
    workflows.process("Indonesian", "id", tmp_path, compare_file=source)
    assert (tmp_path / "id_missing.txt").read_text().splitlines() == ["zaitun", "anak"]


def test_indonesian_comparison_distinguishes_ambiguous_words_and_spelling_variants(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        workflows.anki,
        "notes_in_deck",
        lambda deck: [note(1, "Aku nggak suka makanan")],
    )
    source = tmp_path / "source.txt"
    source.write_text("aku\nmengaku\nenggak\nmakan\nmakanan\n", encoding="utf-8")
    workflows.process("Indonesian", "id", tmp_path, compare_file=source)
    assert (tmp_path / "id_missing.txt").read_text().splitlines() == [
        "mengaku",
        "makan",
    ]


def test_repeated_front_is_tagged(tmp_path, monkeypatch):
    front = "They joked about getting down and dirty"
    monkeypatch.setattr(
        workflows.anki, "notes_in_deck", lambda deck: [note(1, front), note(2, front)]
    )
    calls = []
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    result = workflows.process("English", "en", tmp_path)
    assert calls == [("addTags", {"notes": [2], "tags": "!DUPLICATED"})]
    assert not result["problems"]


def test_three_independent_decks_update_and_repeat_idempotently(tmp_path, monkeypatch):
    import copy

    decks = {
        "English": [note(1, "Coffee"), note(2, "coffee")],
        "Indonesian": [note(3, "Coffee"), note(4, "coffee")],
        "Mandarin": [note(5, "你好"), note(6, "你好")],
    }
    originals = {n["noteId"]: n for notes in decks.values() for n in notes}
    calls = []

    def call(action, **params):
        calls.append((action, params))
        if action in {"addTags", "removeTags"}:
            for note_id in params["notes"]:
                tags = originals[note_id]["tags"]
                if action == "addTags":
                    tags.append(params["tags"])
                else:
                    tags.remove(params["tags"])
        elif action == "updateNoteFields":
            update = params["note"]
            for field, value in update["fields"].items():
                originals[update["id"]]["fields"][field]["value"] = value

    monkeypatch.setattr(
        workflows.anki, "notes_in_deck", lambda deck: copy.deepcopy(decks[deck])
    )
    monkeypatch.setattr(workflows.anki, "call", call)
    sources = {"en": "coffee\ntea\n", "id": "coffee\ntea\n", "zh": "你好\n谢谢\n"}
    for language, text in sources.items():
        (tmp_path / f"{language}.txt").write_text(text, encoding="utf-8")
    for deck, language in [("English", "en"), ("Indonesian", "id"), ("Mandarin", "zh")]:
        result = workflows.process(
            deck, language, tmp_path, compare_file=tmp_path / f"{language}.txt"
        )
        assert result["duplicates"] == 1 and result["missing"] == 1
    assert [n["noteId"] for n in originals.values() if "!DUPLICATED" in n["tags"]] == [
        2,
        4,
        6,
    ]
    assert originals[5]["fields"]["Pinyin"]["value"] == "ni2 hao3"
    assert (tmp_path / "en_missing.txt").read_text(encoding="utf-8") == "tea\n"
    assert (tmp_path / "id_missing.txt").read_text(encoding="utf-8") == "tea\n"
    assert (tmp_path / "zh_missing.txt").read_text(encoding="utf-8") == "谢谢\n"
    calls.clear()
    for deck, language in [("English", "en"), ("Indonesian", "id"), ("Mandarin", "zh")]:
        workflows.process(
            deck, language, tmp_path, compare_file=tmp_path / f"{language}.txt"
        )
    assert not calls


def test_mandarin_comparison_preserves_source_words(tmp_path, monkeypatch):
    notes = [note(1, "我不客气了"), note(2, "大学生"), note(3, "我不客气了")]
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: notes)
    calls = []
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    source = tmp_path / "source.txt"
    source.write_text("不客气\n后年\n本1\n学生\n后年\n本2\n", encoding="utf-8")
    result = workflows.process("Mandarin", "zh", tmp_path, compare_file=source)
    assert result["missing"] == 3
    assert (tmp_path / "zh_missing.txt").read_text().splitlines() == [
        "后年",
        "本",
        "学生",
    ]
    assert "不客气" not in (tmp_path / "zh_words.txt").read_text().splitlines()
    assert ("addTags", {"notes": [3], "tags": "!DUPLICATED"}) in calls


def test_mandarin_comparison_requires_one_word_per_line(tmp_path, monkeypatch):
    monkeypatch.setattr(workflows.anki, "notes_in_deck", lambda deck: [note(1, "你好")])
    source = tmp_path / "source.txt"
    source.write_text("你好 谢谢\n", encoding="utf-8")
    with pytest.raises(ValueError, match="one word per line"):
        workflows.process("Mandarin", "zh", tmp_path, compare_file=source)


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
        ("一月", "yi1 yue4"),
        ("一楼", "yi1 lou2"),
        ("一年级一班", "yi1 nian2 ji2 yi1 ban1"),
        ("一月一日", "yi1 yue4 yi1 ri4"),
        ("一号", "yi1 hao4"),
        ("大一号", "da4 yi2 hao4"),
        ("一日三餐", "yi2 ri4 san1 can1"),
        ("银行", "yin2 hang2"),
        ("没关系", "mei2 guan1 xi5"),
        ("对不起", "dui4 bu5 qi3"),
        ("你，好", "ni3 ， hao3"),
        ("睡不着", "shui4 bu4 zhao2"),
        ("睡得着", "shui4 de5 zhao2"),
        ("听不见", "ting1 bu5 jian4"),
        ("看不懂", "kan4 bu5 dong3"),
        ("不认识", "bu2 ren4 shi5"),
        ("认识论", "ren4 shi2 lun4"),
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


def test_missing_source_does_not_change_anki(tmp_path, monkeypatch):
    monkeypatch.setattr(
        workflows.anki, "notes_in_deck", lambda deck: [note(1, "Coffee")]
    )
    calls = []
    monkeypatch.setattr(
        workflows.anki, "call", lambda action, **params: calls.append((action, params))
    )
    with pytest.raises(FileNotFoundError):
        workflows.process("English", "en", tmp_path, compare_file=tmp_path / "missing")
    assert not calls and not (tmp_path / "en_words.txt").exists()


def test_failed_deck_does_not_stop_the_other_decks(monkeypatch):
    from anki_insights import cli

    calls = []

    def process(deck, *args):
        calls.append(deck)
        if deck == "🇦🇺":
            raise ValueError("bad English deck")
        return {
            "notes": 1,
            "words": 1,
            "duplicates": 0,
            "tagged": 0,
            "untagged": 0,
            "pinyin": 0,
            "pinyin_ready": 1,
            "missing": None,
            "problems": [],
        }

    monkeypatch.setattr(cli, "process", process)
    assert cli.run(cli.parser().parse_args(["--dry-run"])) == 1
    assert calls == ["🇦🇺", "🇮🇩", "🇨🇳"]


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


@pytest.mark.parametrize("link", ["symbolic", "hard"])
def test_comparison_input_cannot_be_overwritten_by_any_deck(
    tmp_path, monkeypatch, link
):
    from anki_insights import cli

    source = tmp_path / "id_words.txt"
    source.write_text("original\n", encoding="utf-8")
    alias = tmp_path / "source.txt"
    if link == "symbolic":
        alias.symlink_to(source)
    else:
        alias.hardlink_to(source)
    calls = []
    monkeypatch.setattr(cli, "process", lambda *args: calls.append(args))
    args = cli.parser().parse_args(
        ["--compare-en", str(alias), "--output", str(tmp_path)]
    )
    assert cli.run(args) == 1
    assert not calls
    assert source.read_text(encoding="utf-8") == "original\n"
