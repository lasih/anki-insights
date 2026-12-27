import json
import re
import unicodedata
from pathlib import Path

from anki_insights import anki, cli, workflows
from anki_insights.languages.russian import russian_comparison_forms

ROOT = Path(__file__).resolve().parents[1]


def note(nid, front, tags=()):
    return {
        "noteId": nid,
        "tags": list(tags),
        "fields": {"Front": {"value": front}, "Back": {"value": "English"}},
    }


def test_russian_source_contains_only_unique_headwords_in_order():
    config = json.loads((ROOT / "word-lists.json").read_text(encoding="utf-8"))
    path = ROOT / config["ru"]
    words = path.read_text(encoding="utf-8").splitlines()
    assert workflows.compare(path, "ru") == words
    assert all(
        re.fullmatch("[а-яё]+(?:-[а-яё]+)*", word)
        and word == unicodedata.normalize("NFC", word)
        for word in words
    )
    assert words[:5] == ["я", "не", "что", "в", "это"]
    assert {"привет", "пожаловать", "актёр", "учитель", "инженер", "всё", "все"} <= set(
        words
    )
    assert {
        "деньги",
        "ребёнок",
        "год",
        "носок",
        "воскресенье",
        "по-русски",
        "январь",
        "идти",
    } <= set(words)
    assert {
        "актер",
        "деньга",
        "мне",
        "джон",
        "актерами",
        "тебя",
        "будет",
        "сша",
    }.isdisjoint(words)


def test_russian_written_words_preserve_inflections_and_yo():
    text = "<b>МА́МА</b> мама мамы, ша́р [sound:голос.mp3] ёлка елка е\u0308лка"
    assert workflows.tokens(text, "ru") == {"мама", "мамы", "шар", "ёлка", "елка"}
    assert workflows.tokens("Моё имя — Андрей. Кто‑то по-русски.", "ru") == {
        "моё",
        "имя",
        "андрей",
        "кто-то",
        "по-русски",
    }


def test_russian_comparisons_cover_cases_verbs_and_irregular_forms():
    fronts = [
        "Дети читали интересные книги.",
        "Я видел двух людей.",
        "Шёл к друзьям.",
        "У меня нет денег.",
        "Актеры работали в театре.",
        "Кто-то видел кого-нибудь?",
        "Она говорит по-русски.",
    ]
    written = set().union(*(workflows.tokens(text, "ru") for text in fronts))
    forms = russian_comparison_forms(fronts, written)
    assert written <= forms
    assert {
        "ребёнок",
        "читать",
        "интересный",
        "книга",
        "человек",
        "идти",
        "друг",
        "деньги",
        "актёр",
        "работать",
        "театр",
        "кто-нибудь",
        "говорить",
    } <= forms
    assert {"прочитать", "деньга", "по", "нибудь"}.isdisjoint(forms)
    assert "всё" not in russian_comparison_forms(["Все здесь."], {"все", "здесь"})


def test_russian_cli_preview_apply_and_repeat(
    five_decks, tmp_path, monkeypatch, capsys
):
    notes = [
        note(4, "МАМЫ чита́ли"),
        note(2, "Мамы читали книги"),
        note(1, "Мама", ["!DUPLICATED"]),
        note(3, "Актёр"),
        note(5, "актер"),
        note(6, "<br>", ["!DUPLICATED"]),
    ]
    calls = []

    def call(action, **params):
        calls.append((action, params["notes"]))
        assert params["tags"] == "!DUPLICATED"
        for n in notes:
            if n["noteId"] in params["notes"]:
                n["tags"] = [params["tags"]] if action == "addTags" else []

    monkeypatch.setattr(anki, "notes_in_deck", {"Russian": notes}.__getitem__)
    monkeypatch.setattr(anki, "call", call)
    monkeypatch.chdir(tmp_path)
    Path("config.json").write_text(json.dumps({"ru": "Russian"}))
    Path("source.txt").write_text(
        "яблоко\nМА́МА\nкнига\nчитать\nактёр\nгруша\nяблоко\n", encoding="utf-8"
    )
    args = ["--config", "config.json", "--deck", "ru", "--compare-ru", "source.txt"]
    assert cli.run(cli.parser().parse_args([*args, "--dry-run"])) == 0
    preview = capsys.readouterr().out
    assert "Russian (Russian)" in preview
    assert "2 missing words" in preview
    assert "1 to tag, 1 to untag" in preview
    assert not calls and not Path("vocabulary").exists()
    assert cli.run(cli.parser().parse_args(args)) == 0
    assert calls == [("addTags", [4]), ("removeTags", [1])]
    assert Path("vocabulary/ru_words.txt").read_text().splitlines() == sorted(
        ["мама", "мамы", "книги", "читали", "актёр", "актер"]
    )
    assert Path("vocabulary/ru_missing.txt").read_text().splitlines() == [
        "яблоко",
        "груша",
    ]
    calls.clear()
    assert cli.run(cli.parser().parse_args(args)) == 0
    assert not calls


def test_language_warning_preserves_written_coverage_and_ignores_markup(tmp_path):
    notes = [
        note(1, "Учу English"),
        note(2, "<span title='пример'>Hello</span> [sound:звук.mp3]"),
        note(3, "hello"),
        note(4, "123"),
    ]
    preview = workflows.process("Study", "ru", tmp_path, dry_run=True, notes=notes)
    assert any(
        "2 of 4 fronts" in message and "Cyrillic" in message
        for message in preview["problems"]
    )
    assert preview["words"] == 3
    assert preview["tagged"] == 1
    assert not list(tmp_path.iterdir())
