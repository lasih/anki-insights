import subprocess
import sys

import pytest
from typer.testing import CliRunner

from anki_insights.cli import app, main
from tests.conftest import note

runner = CliRunner()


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
    from tests.test_deduplicate import DummyTokenizer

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
    from anki_insights.anki import AnkiClientError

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
