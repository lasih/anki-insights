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


def test_default_inventories_are_language_isolated_and_aliases_share_a_folder(
    tmp_path, monkeypatch, client
):
    from anki_insights import export_deck_vocabulary
    from tests.helpers import DummyTokenizer

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    for language, folder, code, text in [
        ("English", "english", "en", "hello"),
        ("indonesian", "indonesian", "id", "halo"),
        ("Mandarin", "mandarin", "zh", "你好"),
    ]:
        client.notes = [note(1, text)]
        export_deck_vocabulary(language, language, client=client)
        path = tmp_path / "data" / folder / "vocabulary" / f"{code}_deck_words.txt"
        assert path.read_text() == text + "\n"
    client.notes = [note(1, "selamat")]
    export_deck_vocabulary("id", "id", client=client)
    assert (
        tmp_path / "data/indonesian/vocabulary/id_deck_words.txt"
    ).read_text() == "selamat\n"
    assert (
        tmp_path / "data/english/vocabulary/en_deck_words.txt"
    ).read_text() == "hello\n"
    assert (
        tmp_path / "data/mandarin/vocabulary/zh_deck_words.txt"
    ).read_text() == "你好\n"
