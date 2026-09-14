"""Exercise the default workspace layout through the installed command adapters."""

from typer.testing import CliRunner

from anki_insights.cli import app
from tests.helpers import ExampleNormalizer, note


def test_commands_share_data_defaults_and_keep_the_working_root_clear(
    tmp_path, monkeypatch, client
):
    monkeypatch.chdir(tmp_path)
    client.notes = [note(1, "menjual", "to sell")]
    for module in ("vocabulary", "deduplicate", "invert"):
        monkeypatch.setattr(f"anki_insights.{module}.AnkiClient", lambda url: client)
    for module in ("vocabulary", "cli"):
        monkeypatch.setattr(
            f"anki_insights.{module}.LexicalNormalizer",
            lambda language: ExampleNormalizer(),
        )
    source = tmp_path / "data" / "indonesian" / "sources" / "frequent_words.txt"
    source.parent.mkdir(parents=True)
    source.write_text("jual\nmakan\n")
    runner = CliRunner()
    common = ["--language", "id", "--normalization", "lemma"]
    for args in [
        ["deck-vocabulary", "--deck", "id", *common],
        ["frequency-vocabulary", str(source), *common],
        ["missing-words", *common],
        ["dedup", "--deck", "id", "--no-tag-duplicates", *common],
        ["invert", "--source-deck", "id", "--target-deck", "en"],
    ]:
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.output

    assert (
        tmp_path / "data/indonesian/vocabulary/id_missing_lemmas.txt"
    ).read_text() == "makan\n"
    assert (tmp_path / "data/indonesian/reports/dedup_id_id_lemma_report.csv").is_file()
    assert len(list((tmp_path / "data/shared/backups").glob("*/snapshot.json"))) == 1
    assert sorted(path.name for path in tmp_path.iterdir()) == ["data"]
