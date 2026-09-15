import csv
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from anki_insights.anki import AnkiClientError
from anki_insights.cli import app, main
from tests.helpers import DummyTokenizer, note

runner = CliRunner()


def test_report_slugs_distinguish_flag_decks():
    from anki_insights.cli import _deck_slug

    assert _deck_slug("🇮🇩") != _deck_slug("🇦🇺")
    assert _deck_slug("test") == "test"
    assert _deck_slug("a/b") != _deck_slug("a b")


@pytest.mark.parametrize(
    ("command", "tag", "ids"),
    [
        ("less-than-words", "less_than_2_words", [1]),
        ("over-words", "over_2_words", [3]),
    ],
)
def test_word_commands(monkeypatch, client, command, tag, ids):
    client.notes = [note(1, "one"), note(2, "one two"), note(3, "one two three")]
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: client)
    args = [command, "2", "--deck", "test"]
    preview = runner.invoke(app, [*args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert f"matched=1 tag={tag}" in preview.output
    assert client.tags == []
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert f"tagged=1 tag={tag}" in result.output
    assert client.tags == [(ids, tag)]


@pytest.mark.parametrize(
    "args",
    [
        ["less-than-words", "-1", "--deck", "test"],
        ["over-words", "2"],
        ["over-words", "1.5", "--deck", "test"],
    ],
)
def test_invalid_cli_arguments(args):
    assert runner.invoke(app, args).exit_code == 2


def test_dedup_offline_demo():
    pytest.importorskip("spacy")
    result = runner.invoke(app, ["dedup", "--language", "en"])
    assert result.exit_code == 0, result.output
    assert "kept=2 duplicates=1" in result.output


def test_dedup_live_adapter(monkeypatch, client, tmp_path):
    client.notes = [note(1, "apple"), note(2, "apple")]
    monkeypatch.setattr(
        "anki_insights.cli.build_tokenizer", lambda lang: DummyTokenizer()
    )
    monkeypatch.setattr("anki_insights.deduplicate.AnkiClient", lambda url: client)
    result = runner.invoke(
        app, ["dedup", "--deck", "test", "--output-dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    assert "kept=1 duplicates=1" in result.output
    assert (tmp_path / "dedup_test_report.csv").exists()
    assert client.tags == [([2], "token_duplicate")]


def test_explicit_surface_dedup_matches_inventory_normalization(
    monkeypatch, client, tmp_path
):
    from anki_insights import build_vocabulary_tokenizer, deck_vocabulary

    pytest.importorskip("spacy")
    client.notes = [
        note(1, "APPLE café don't banana pear"),
        note(
            2,
            "<b>apple</b><br>CAFE\u0301 <span>don’t</span> "
            "{{c1::banana::hidden}}<div>pear</div>"
            "[sound:hidden.mp3]<script>hidden</script><style>hidden</style>",
        ),
    ]
    monkeypatch.setattr("anki_insights.deduplicate.AnkiClient", lambda url: client)
    result = runner.invoke(
        app,
        [
            "dedup",
            "--deck",
            "test",
            "--normalization",
            "surface",
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "kept=1 duplicates=1" in result.output
    with (tmp_path / "dedup_test_report.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    inventory = deck_vocabulary(client.notes, build_vocabulary_tokenizer("en"))
    assert rows[0]["tokens"] == rows[1]["tokens"] == " | ".join(inventory.words)
    assert client.tags == [([2], "token_duplicate")]


def test_explicit_surface_dedup_decodes_raw_fields_once(monkeypatch, client, tmp_path):
    class CaseSensitiveTokenizer:
        def tokenize(self, text):
            return set(text.split())

    monkeypatch.setattr(
        "anki_insights.cli.build_vocabulary_tokenizer",
        lambda lang: CaseSensitiveTokenizer(),
    )
    monkeypatch.setattr("anki_insights.deduplicate.AnkiClient", lambda url: client)
    client.notes = [
        note(1, "&lt;APPLE&gt;"),
        note(2, "&lt;apple&gt;"),
        note(3, "&amp;lt;apple&amp;gt;"),
    ]
    result = runner.invoke(
        app,
        [
            "dedup",
            "--deck",
            "test",
            "--normalization",
            "surface",
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "kept=2 duplicates=1" in result.output
    with (tmp_path / "dedup_test_report.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert [row["tokens"] for row in rows] == [
        "<apple>",
        "<apple>",
        "&lt;apple&gt;",
    ]
    assert client.tags == [([2], "token_duplicate")]


def test_invert_command(monkeypatch, client, tmp_path):
    client.notes = [note(1, "front", "back")]
    monkeypatch.setattr("anki_insights.invert.AnkiClient", lambda url: client)
    result = runner.invoke(
        app,
        [
            "invert",
            "--source-deck",
            "a",
            "--target-deck",
            "b",
            "--backup-root",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "found=1 created=1" in result.output
    assert client.created[0]["fields"] == {"Front": "back", "Back": "front"}


def test_main_reports_connection_errors(monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise AnkiClientError("AnkiConnect request failed")

    monkeypatch.setattr("anki_insights.cli.run_word_flag", fail)
    with pytest.raises(SystemExit) as exc:
        main(["over-words", "2", "--deck", "test"])
    assert exc.value.code == 1
    assert "AnkiConnect request failed" in capsys.readouterr().err


def test_cli_startup_does_not_import_nlp():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from anki_insights.cli import app
assert not {'spacy', 'jieba', 'underthesea', 'sudachipy', 'opencc'} & sys.modules.keys()
""",
        ],
        check=True,
    )


def test_mandarin_word_command(monkeypatch, client):
    pytest.importorskip("jieba")
    client.notes = [note(1, "你好世界你好"), note(2, "你好")]
    monkeypatch.setattr("anki_insights.prune.AnkiClient", lambda url: client)
    result = runner.invoke(
        app, ["over-words", "2", "--deck", "Mandarin", "--language", "zh"]
    )
    assert result.exit_code == 0, result.output
    assert client.tags == [([1], "over_2_words")]


def test_vocabulary_workflow_commands(monkeypatch, client, tmp_path):
    from anki_insights import load_words

    client.notes = [note(1, "saya makan"), note(2, "makan nasi")]
    monkeypatch.setattr("anki_insights.vocabulary.AnkiClient", lambda url: client)
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    common = ["--language", "indonesian", "--output-dir", str(tmp_path)]
    deck = runner.invoke(
        app, ["deck-vocabulary", "--deck", "🇮🇩", "--deck", "Extra", *common]
    )
    assert deck.exit_code == 0, deck.output
    assert "notes=2 empty=0 words=3" in deck.output
    assert load_words(tmp_path / "id_deck_words.txt") == ["makan", "nasi", "saya"]
    source = tmp_path / "download.txt"
    source.write_text("rank\tword\tcount\n1\tsaya\t300\n2\tminum\t200\n3\tdua\t100\n")
    frequent = runner.invoke(
        app,
        [
            "frequency-vocabulary",
            str(source),
            *common,
            "--word-column",
            "2",
            "--delimiter",
            "tab",
            "--skip-lines",
            "1",
        ],
    )
    assert frequent.exit_code == 0, frequent.output
    assert load_words(tmp_path / "id_frequent_words.txt") == ["saya", "minum", "dua"]
    missing = runner.invoke(app, ["missing-words", *common])
    assert missing.exit_code == 0, missing.output
    assert "covered=1 missing=2 coverage=33.3%" in missing.output
    assert load_words(tmp_path / "id_missing_words.txt") == ["minum", "dua"]
    limited = runner.invoke(app, ["missing-words", *common, "--limit", "2"])
    assert limited.exit_code == 0, limited.output
    assert "covered=1 missing=1 coverage=50.0%" in limited.output
    assert load_words(tmp_path / "id_missing_words.txt") == ["minum"]
    assert client.tags == client.created == client.decks == []


@pytest.mark.parametrize(
    "args",
    [
        ["deck-vocabulary", "--language", "id"],
        ["deck-vocabulary", "--deck", "test"],
        ["frequency-vocabulary", "missing-file.txt", "--language", "en"],
        ["missing-words", "--language", "en", "--limit", "0"],
    ],
)
def test_invalid_vocabulary_cli_arguments(args):
    assert runner.invoke(app, args).exit_code == 2


def test_missing_words_reports_missing_inventory(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["missing-words", "--language", "en", "--output-dir", str(tmp_path)])
    assert exc.value.code == 1
    assert "en_deck_words.txt" in capsys.readouterr().err


def test_missing_words_needs_no_nlp_libraries(tmp_path):
    (tmp_path / "en_deck_words.txt").write_text("apple\n")
    (tmp_path / "en_frequent_words.txt").write_text("banana\napple\n")
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from anki_insights.cli import main
try:
    main(['missing-words', '--language', 'en', '--output-dir', sys.argv[1]])
except SystemExit as exc:
    assert exc.code == 0
assert not {'spacy', 'jieba', 'underthesea', 'sudachipy', 'opencc'} & sys.modules.keys()
""",
            str(tmp_path),
        ],
        check=True,
    )
    assert (tmp_path / "en_missing_words.txt").read_text() == "banana\n"


def test_frequency_command_reports_invalid_csv(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    source = tmp_path / "broken.csv"
    source.write_text('"apple,300\n')
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "frequency-vocabulary",
                str(source),
                "--language",
                "en",
                "--word-column",
                "1",
                "--delimiter",
                "comma",
                "--output-dir",
                str(tmp_path),
            ]
        )
    assert exc.value.code == 1
    assert "broken.csv:1: invalid delimited row" in capsys.readouterr().err
    assert not (tmp_path / "en_frequent_words.txt").exists()
