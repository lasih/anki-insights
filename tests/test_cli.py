import json
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from anki_insights.cli import app
from tests.test_insights import Words, note

runner = CliRunner()


@pytest.fixture(autouse=True)
def fast_tokenizer(monkeypatch):
    monkeypatch.setattr("anki_insights.cli.build_tokenizer", lambda language: Words())


@pytest.mark.parametrize(
    "command",
    [
        "doctor",
        "decks",
        "models",
        "analyze",
        "plan",
        "dedup",
        "snapshot",
        "invert",
        "prune",
    ],
)
def test_command_help(command):
    assert runner.invoke(app, [command, "--help"]).exit_code == 0


def test_analyze_offline_end_to_end(tmp_path):
    source = tmp_path / "notes.json"
    source.write_text(json.dumps([note(1, "hello world"), note(2, "hello")]))
    result = runner.invoke(
        app,
        ["analyze", "--input", str(source), "--output-dir", str(tmp_path / "report")],
    )
    assert result.exit_code == 0, result.output
    assert "notes=2" in result.output
    assert (tmp_path / "report/index.html").exists()


def test_bad_input_is_actionable(tmp_path):
    source = tmp_path / "bad.json"
    source.write_text("null")
    result = runner.invoke(app, ["analyze", "--input", str(source)])
    assert result.exit_code == 1
    assert "JSON array" in result.output


def test_dedup_offline_demo_does_not_depend_on_repository_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["dedup"])
    assert result.exit_code == 0, result.output
    assert "kept=1 duplicates=1" in result.output
    assert (tmp_path / "reports/dedup_offline_report.csv").exists()


def test_dedup_cli_does_not_tag_by_default(monkeypatch, tmp_path):
    run = Mock(return_value=Mock(keep_ids=[1], duplicate_ids=[2]))
    monkeypatch.setattr("anki_insights.cli.run_deduplication", run)
    result = runner.invoke(
        app, ["dedup", "--deck", "English", "--output-dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    assert run.call_args.args[0].tag_duplicates is False


def test_invert_cli_previews_by_default(monkeypatch):
    captured = []

    def inverter(config):
        captured.append(config)
        return Mock(run=lambda: {"found": 1, "created": 0, "planned": 1})

    monkeypatch.setattr("anki_insights.cli.Inverter", inverter)
    result = runner.invoke(app, ["invert", "--source-deck", "a", "--target-deck", "b"])
    assert result.exit_code == 0, result.output
    assert captured[0].dry_run


def test_prune_cli_previews_by_default(monkeypatch):
    captured = []

    def prune(config):
        captured.append(config)
        return Mock(
            checked=0, removed_ids=[], dry_run=config.dry_run, candidates=[], backup=""
        )

    monkeypatch.setattr("anki_insights.cli.prune_long_cards", prune)
    result = runner.invoke(app, ["prune", "--deck", "English"])
    assert result.exit_code == 0, result.output
    assert captured[0].dry_run
    assert "would_remove=0" in result.output


def test_conflicting_sources_rejected(tmp_path):
    result = runner.invoke(
        app, ["analyze", "--deck", "a", "--input", str(tmp_path / "x")]
    )
    assert result.exit_code == 1
    assert "exactly one" in result.output


def test_plan_offline_end_to_end(tmp_path):
    candidates = tmp_path / "candidates.json"
    reference = tmp_path / "reference.json"
    candidates.write_text(json.dumps([note(1, "hello world")]))
    reference.write_text(json.dumps([note(9, "hello")]))
    result = runner.invoke(
        app,
        [
            "plan",
            "--input",
            str(candidates),
            "--reference",
            str(reference),
            "--output",
            str(tmp_path / "plan.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads((tmp_path / "plan.json").read_text())["introduced_tokens"] == [
        "world"
    ]


def test_profile_run_is_offline_and_resolves_paths(tmp_path, monkeypatch):
    data = tmp_path / "notes.json"
    data.write_text(json.dumps([note(1, "hello")]))
    config = tmp_path / "profiles.toml"
    config.write_text('[profiles.english]\ninput="notes.json"\n')
    monkeypatch.chdir(tmp_path.parent)
    result = runner.invoke(app, ["run", "--config", str(config)])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "reports/english/index.html").exists()
