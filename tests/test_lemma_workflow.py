import csv
import json
import random
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from anki_insights import (
    DedupConfig,
    LexicalNormalizer,
    dedup_lemmas,
    export_deck_vocabulary,
    export_lemma_coverage,
    export_missing_words,
    import_frequency_vocabulary,
    run_lemma_deduplication,
)
from anki_insights.cli import app
from anki_insights.inventory import analysis_path
from anki_insights.normalization import Lexeme
from tests.helpers import DummyTokenizer, ExampleNormalizer, note

runner = CliRunner()


def test_dedup_keeps_derivations_and_separates_form_review():
    result = dedup_lemmas(
        [
            note(1, "menjual"),
            note(2, "dijual"),
            note(3, "menjual dijual"),
            note(4, "makanan"),
            note(5, "makan"),
            note(6, "belajar"),
            note(7, "pelajaran"),
        ],
        ExampleNormalizer(),
    )
    assert result.keep_ids == [1, 4, 5, 6, 7]
    assert result.review_ids == [2]
    assert result.duplicate_ids == [3]
    assert result.rows[1]["new_forms"] == "dijual"
    assert result.rows[1]["new_grammar"] == "jual [Voice=Pass]"


def test_grammar_changes_are_reviewed_even_without_new_spelling():
    class GrammarNormalizer(ExampleNormalizer):
        def analyze_many(self, texts):
            for text in texts:
                yield [Lexeme("read", "read", "read", text)]

    result = dedup_lemmas(
        [note(1, "Tense=Pres"), note(2, "Tense=Past")], GrammarNormalizer()
    )
    assert result.review_ids == [2]
    assert result.rows[1]["new_forms"] == ""


def test_html_entities_are_decoded_once_in_lemma_dedup():
    result = dedup_lemmas([note(1, "&lt;hello&gt;")], ExampleNormalizer())
    assert result.rows[0]["forms"] == "<hello>"


def test_english_irregular_forms_are_retained_for_review():
    pytest.importorskip("spacy")
    pytest.importorskip("en_core_web_sm")
    result = dedup_lemmas(
        [note(1, "I go home."), note(2, "I went home."), note(3, "I went home.")],
        LexicalNormalizer("en"),
    )
    assert result.keep_ids == [1]
    assert result.review_ids == [2]
    assert result.duplicate_ids == [3]


def test_lemma_runner_tags_only_after_export_and_can_preview(tmp_path, client):
    client.notes = [note(1, "menjual"), note(2, "dijual"), note(3, "menjual")]
    report = tmp_path / "lemma.csv"
    preview = DedupConfig("unused", "🇮🇩", "Front", str(report), tag_duplicates=False)
    result = run_lemma_deduplication(preview, ExampleNormalizer(), client=client)
    assert result.review_ids == [2]
    assert client.tags == []
    assert client.removed_tags == []
    assert (
        json.loads(report.with_suffix(".profile.json").read_text())
        == ExampleNormalizer.profile
    )
    config = DedupConfig("unused", "🇮🇩", "Front", str(report))
    run_lemma_deduplication(config, ExampleNormalizer(), client=client)
    assert client.tags == [([3], "lemma_duplicate"), ([2], "lemma_review")]
    assert client.removed_tags == [([1, 2, 3], "lemma_duplicate lemma_review")]
    assert client.created == []
    with report.open() as handle:
        assert [r["status"] for r in csv.DictReader(handle)] == [
            "KEEP",
            "REVIEW_FORM",
            "DUPLICATE",
        ]


def test_lemma_runner_rejects_old_cache_before_anki(tmp_path, client):
    config = DedupConfig(
        "unused", "deck", "Front", str(tmp_path / "x.csv"), token_cache_path="old.json"
    )
    with pytest.raises(ValueError, match="fresh analysis"):
        run_lemma_deduplication(config, ExampleNormalizer(), client=client)
    assert client.queries == []


def test_incomplete_batch_leaves_previous_report_and_tags_alone(tmp_path, client):
    class Broken(ExampleNormalizer):
        def analyze_many(self, texts):
            return iter([])

    client.notes = [note(1, "menjual")]
    report = tmp_path / "x.csv"
    report.write_text("previous")
    with pytest.raises(ValueError):
        run_lemma_deduplication(
            DedupConfig("unused", "deck", "Front", str(report)), Broken(), client=client
        )
    assert report.read_text() == "previous"
    assert client.tags == []


def test_cli_lemma_workflow_and_offline_comparison(tmp_path, monkeypatch, client):
    client.notes = [note(1, "menjual makanan belajar")]
    monkeypatch.setattr("anki_insights.vocabulary.AnkiClient", lambda url: client)
    monkeypatch.setattr(
        "anki_insights.vocabulary.LexicalNormalizer", lambda lang: ExampleNormalizer()
    )
    common = [
        "--language",
        "id",
        "--normalization",
        "lemma",
        "--output-dir",
        str(tmp_path),
    ]
    source = tmp_path / "frequency.csv"
    source.write_text(
        "word,count\nmenjual,100\njual,90\nmakan,80\npelajaran,70\nsepatu,60\n"
    )
    for args in [
        ["deck-vocabulary", "--deck", "🇮🇩", *common],
        [
            "frequency-vocabulary",
            str(source),
            "--word-column",
            "1",
            "--delimiter",
            "comma",
            "--skip-lines",
            "1",
            *common,
        ],
        ["missing-words", *common],
    ]:
        result = runner.invoke(app, args)
        assert result.exit_code == 0, result.output
    assert "exact=1 lemma=1 related=2 missing=1 coverage=40.0%" in result.output
    assert (
        tmp_path / "id_missing_words.txt"
    ).read_text() == "makan\npelajaran\nsepatu\n"
    assert (tmp_path / "id_related_words.txt").read_text() == "makan\npelajaran\n"
    assert (tmp_path / "id_coverage.csv").exists()
    assert (
        tmp_path / "id_missing_lemmas.txt"
    ).read_text() == "makan\npelajaran\nsepatu\n"
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from anki_insights import export_lemma_coverage
result = export_lemma_coverage('id', output_dir=sys.argv[1])
assert result.covered_words == 2
assert not {'spacy', 'jieba', 'spacy_lookups_data'} & sys.modules.keys()
""",
            str(tmp_path),
        ],
        check=True,
    )


def test_switching_back_to_surface_invalidates_old_evidence(
    tmp_path, monkeypatch, client
):
    monkeypatch.setattr(
        "anki_insights.vocabulary.LexicalNormalizer", lambda lang: ExampleNormalizer()
    )
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda lang: DummyTokenizer(),
    )
    client.notes = [note(1, "menjual")]
    source = tmp_path / "freq.txt"
    source.write_text("jual\n")
    for mode in ("lemma", "surface"):
        export_deck_vocabulary(
            "id", "id", client=client, output_dir=tmp_path, normalization=mode
        )
        import_frequency_vocabulary(
            source, "id", output_dir=tmp_path, normalization=mode
        )
        assert analysis_path(tmp_path / "id_deck_words.txt").exists() == (
            mode == "lemma"
        )
        assert analysis_path(tmp_path / "id_frequent_words.txt").exists() == (
            mode == "lemma"
        )
    with pytest.raises(ValueError, match="Missing lemma analysis"):
        export_lemma_coverage("id", output_dir=tmp_path)


def test_cli_lemma_dedup(tmp_path, monkeypatch, client):
    client.notes = [note(1, "menjual"), note(2, "dijual"), note(3, "menjual")]
    monkeypatch.setattr(
        "anki_insights.cli.LexicalNormalizer", lambda lang: ExampleNormalizer()
    )
    monkeypatch.setattr("anki_insights.deduplicate.AnkiClient", lambda url: client)
    result = runner.invoke(
        app,
        [
            "dedup",
            "--deck",
            "test",
            "--language",
            "id",
            "--normalization",
            "lemma",
            "--no-tag-duplicates",
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "kept=1 review=1 duplicates=1" in result.output
    assert client.tags == []


@pytest.mark.parametrize(
    "suffix",
    [
        "coverage.csv",
        "related_words.txt",
        "missing_lemmas.txt",
        "deck_words.analysis.json",
    ],
)
def test_frequency_source_cannot_be_a_lemma_workflow_output(tmp_path, suffix):
    source = tmp_path / f"id_{suffix}"
    source.write_text("preserve my input")
    with pytest.raises(ValueError, match="source must differ"):
        import_frequency_vocabulary(
            source, "id", output_dir=tmp_path, normalization="lemma"
        )
    assert source.read_text() == "preserve my input"


@pytest.mark.parametrize(
    "bad_field", [None, {}, {"value": None}, {"value": 42}, "hello"]
)
def test_malformed_anki_fields_cannot_change_inventory_or_tags(
    tmp_path, client, monkeypatch, bad_field
):
    monkeypatch.setattr(
        "anki_insights.vocabulary.LexicalNormalizer", lambda lang: ExampleNormalizer()
    )
    invalid = note(1)
    invalid["fields"]["Front"] = bad_field
    client.notes = [invalid]
    inventory = tmp_path / "id_deck_words.txt"
    inventory.write_text("previous\n")
    report = tmp_path / "dedup.csv"
    report.write_text("previous report")
    with pytest.raises(ValueError, match="invalid text field"):
        export_deck_vocabulary(
            "id", "id", output_dir=tmp_path, client=client, normalization="lemma"
        )
    with pytest.raises(ValueError, match="invalid text field"):
        run_lemma_deduplication(
            DedupConfig("unused", "id", "Front", str(report)),
            ExampleNormalizer(),
            client=client,
        )
    assert inventory.read_text() == "previous\n"
    assert report.read_text() == "previous report"
    assert client.tags == client.removed_tags == []


@pytest.mark.parametrize("refresh", ["deck", "frequency", "surface_comparison"])
def test_refresh_invalidates_derived_reports_for_only_its_language(
    tmp_path, client, monkeypatch, refresh
):
    monkeypatch.setattr(
        "anki_insights.vocabulary.LexicalNormalizer", lambda lang: ExampleNormalizer()
    )
    client.notes = [note(1, "menjual")]
    source = tmp_path / "source.txt"
    source.write_text("jual\n")
    export_deck_vocabulary(
        "id", "id", output_dir=tmp_path, client=client, normalization="lemma"
    )
    import_frequency_vocabulary(
        source, "id", output_dir=tmp_path, normalization="lemma"
    )
    export_lemma_coverage("id", output_dir=tmp_path)
    other_language = tmp_path / "en_missing_lemmas.txt"
    other_language.write_text("keep\n")
    if refresh == "deck":
        export_deck_vocabulary(
            "id", "id", output_dir=tmp_path, client=client, normalization="lemma"
        )
    elif refresh == "frequency":
        import_frequency_vocabulary(
            source, "id", output_dir=tmp_path, normalization="lemma"
        )
    else:
        export_missing_words("id", output_dir=tmp_path)
    assert other_language.read_text() == "keep\n"
    assert not (tmp_path / "id_coverage.csv").exists()
    assert not (tmp_path / "id_related_words.txt").exists()
    assert not (tmp_path / "id_missing_lemmas.txt").exists()
    assert (tmp_path / "id_missing_words.txt").exists() == (
        refresh == "surface_comparison"
    )


def test_failed_comparison_write_cannot_leave_previous_missing_lists(
    tmp_path, client, monkeypatch
):
    monkeypatch.setattr(
        "anki_insights.vocabulary.LexicalNormalizer", lambda lang: ExampleNormalizer()
    )
    client.notes = [note(1, "menjual")]
    source = tmp_path / "source.txt"
    source.write_text("makan\n")
    export_deck_vocabulary(
        "id", "id", output_dir=tmp_path, client=client, normalization="lemma"
    )
    import_frequency_vocabulary(
        source, "id", output_dir=tmp_path, normalization="lemma"
    )
    export_lemma_coverage("id", output_dir=tmp_path)

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr("anki_insights.vocabulary.save_words", fail)
    with pytest.raises(OSError, match="disk full"):
        export_lemma_coverage("id", output_dir=tmp_path)
    assert not (tmp_path / "id_missing_lemmas.txt").exists()
    assert not (tmp_path / "id_missing_words.txt").exists()


def test_retained_notes_preserve_all_detected_vocabulary_and_grammar_across_batches():
    generator = random.Random(17)
    vocabulary = [
        "menjual",
        "dijual",
        "makanan",
        "makan",
        "belajar",
        "pelajaran",
        "sepatu",
    ]
    notes = [
        note(i, " ".join(generator.sample(vocabulary, generator.randint(1, 4))))
        for i in range(600)
    ]
    normalizer = ExampleNormalizer()
    result = dedup_lemmas(notes, normalizer)
    retained = set(result.keep_ids + result.review_ids)
    original = {
        word
        for words in normalizer.analyze_many(
            n["fields"]["Front"]["value"] for n in notes
        )
        for word in words
    }
    remaining = {
        word
        for words in normalizer.analyze_many(
            n["fields"]["Front"]["value"] for n in notes if n["noteId"] in retained
        )
        for word in words
    }
    assert original == remaining
    assert set(result.duplicate_ids).isdisjoint(retained)
    assert len(retained) + len(result.duplicate_ids) == len(notes)


def test_tag_refresh_removes_obsolete_classification_and_preserves_other_tags(
    tmp_path, client
):
    tags = {1: {"personal"}, 2: {"personal"}}
    client.notes = [note(1, "menjual"), note(2, "dijual")]

    def add(ids, names):
        for note_id in ids:
            tags[note_id].update(names.split())

    def remove(ids, names):
        for note_id in ids:
            tags[note_id].difference_update(names.split())

    client.add_tags = add
    client.remove_tags = remove
    config = DedupConfig("unused", "id", "Front", str(tmp_path / "dedup.csv"))
    run_lemma_deduplication(config, ExampleNormalizer(), client=client)
    assert tags[2] == {"personal", "lemma_review"}
    client.notes[1] = note(2, "makanan")
    run_lemma_deduplication(config, ExampleNormalizer(), client=client)
    assert tags == {1: {"personal"}, 2: {"personal"}}
