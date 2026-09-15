"""Real Indonesian dictionary regressions for learning-target preservation."""

import pytest

from anki_insights.frequency import run_frequency_selection, select_frequency_sentences
from anki_insights.inventory import collect_inventory, compare_inventories
from anki_insights.normalization import LexicalNormalizer
from anki_insights.vocabulary import (
    export_deck_vocabulary,
    export_lemma_coverage,
    import_frequency_vocabulary,
)
from tests.helpers import note


@pytest.fixture(scope="module")
def normalizer():
    pytest.importorskip("spacy")
    pytest.importorskip("spacy_lookups_data")
    return LexicalNormalizer("id")


@pytest.mark.parametrize(
    ("form", "lemma", "root"),
    [
        ("memangku", "pangku", "pangku"),
        ("memangkulah", "pangku", "pangku"),
        ("memangkunya", "pangku", "pangku"),
        ("memangkunyalah", "pangku", "pangku"),
        ("selaku", "selaku", "laku"),
        ("selakulah", "selaku", "laku"),
        ("terpaku", "terpaku", "paku"),
        ("terpakulah", "terpaku", "paku"),
        ("beraku", "beraku", "aku"),
        ("beralah", "beralah", "alah"),
        ("akhirnyalah", "akhirnya", "akhir"),
        ("menurutkulah", "menurut", "turut"),
        ("sepatuku", "sepatu", "sepatu"),
        ("sepatumu", "sepatu", "sepatu"),
        ("sepatukulah", "sepatu", "sepatu"),
        ("sepatumulah", "sepatu", "sepatu"),
        ("bukunyalah", "buku", "buku"),
        ("bukulah", "buku", "buku"),
        ("tamulah", "tamu", "tamu"),
        ("kamulah", "kamu", "kamu"),
        ("ilmulah", "ilmu", "ilmu"),
        ("mengirimiku", "kirimi", "kirim"),
        ("mengiriminya", "kirimi", "kirim"),
        ("mengirimilah", "kirimi", "kirim"),
        ("dicintainya", "cintai", "cinta"),
        ("bertemulah", "bertemu", "temu"),
        ("mematikannya", "mematikannya", "mati"),
        ("menyalakannya", "menyalakannya", "nyala"),
        ("keburukanku", "keburukanku", "buruk"),
    ],
)
def test_dictionary_evidence_and_productive_clitics(normalizer, form, lemma, root):
    words = normalizer.analyze(form)
    assert [(word.form, word.lemma, word.root) for word in words] == [
        (form, lemma, root)
    ]


@pytest.mark.parametrize(
    ("form", "false_target"),
    [
        ("memangku", "memang"),
        ("memangkulah", "memang"),
        ("selaku", "sela"),
        ("selakulah", "sela"),
        ("terpaku", "terpa"),
        ("terpakulah", "terpa"),
        ("akhirnyalah", "akhir"),
    ],
)
def test_false_clitic_matches_cannot_replace_actual_learning_targets(
    normalizer, form, false_target
):
    frequent = collect_inventory([false_target], normalizer)
    coverage = compare_inventories(collect_inventory([form], normalizer), frequent)
    assert coverage.covered_words == 0
    assert coverage.missing_words == [false_target]
    selection = select_frequency_sentences(
        [note(1, form), note(2, false_target)], frequent, normalizer
    )
    assert selection.keep_ids == [2]
    assert selection.covered_words_before == selection.covered_words == {false_target}


def test_saved_indonesian_workflow_preserves_correct_target_representatives(
    tmp_path, client
):
    pytest.importorskip("spacy")
    pytest.importorskip("spacy_lookups_data")
    source = tmp_path / "source.txt"
    source.write_text("memang\nsela\nterpa\njual\nsepatu\nmakan\n", encoding="utf-8")
    import_frequency_vocabulary(
        source, "id", normalization="lemma", output_dir=tmp_path
    )
    client.notes = [
        note(1, "memangku selaku terpaku"),
        note(2, "menjual sepatuku makanan"),
    ]
    export_deck_vocabulary(
        "id", "id", normalization="lemma", output_dir=tmp_path, client=client
    )
    coverage = export_lemma_coverage("id", output_dir=tmp_path)
    assert coverage.covered_words == 2
    assert coverage.missing_words == ["memang", "sela", "terpa", "makan"]
    assert coverage.related_words == ["makan"]
    client.notes.append(note(3, "memang sela terpa"))
    report = tmp_path / "selection.csv"
    selection = run_frequency_selection(
        "id", "id", output_dir=tmp_path, report_path=report, dry_run=True, client=client
    )
    assert selection.keep_ids == [2, 3]
    assert selection.redundant_ids == [1]
    assert selection.covered_words == {"memang", "sela", "terpa", "jual", "sepatu"}
    assert client.tags == client.removed_tags == []
    applied = run_frequency_selection(
        "id", "id", output_dir=tmp_path, report_path=report, client=client
    )
    assert applied == selection
    assert client.tags == [([1], "frequency_duplicate")]
