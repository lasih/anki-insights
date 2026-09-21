import random

import pytest

from anki_insights.frequency import (
    no_frequency_found,
    run_frequency_flag,
    run_frequency_selection,
    select_frequency_sentences,
)
from anki_insights.tokenizers import IndonesianTokenizer
from tests.helpers import note


def test_whole_words_preserve_forms_and_include_connectors():
    notes = [note(1, "BACA"), note(2, "membaca"), note(3, "dan"), note(4, "bacaan")]
    tokenizer = IndonesianTokenizer()
    assert no_frequency_found(notes, ["baca", "dan"], tokenizer) == [2, 4]
    result = select_frequency_sentences(notes, ["baca", "dan"], tokenizer)
    assert result.keep_ids == [1, 3]
    assert result.redundant_ids == [2, 4]


def test_later_sentence_can_replace_earlier_keepers():
    result = select_frequency_sentences(
        [note(1, "apel"), note(2, "apel pir"), note(3, "pir"), note(4, "other")],
        ["APEL", "pir", "missing"],
        IndonesianTokenizer(),
    )
    assert result.keep_ids == [2]
    assert result.covered_words == result.covered_words_before == {"apel", "pir"}
    assert result.total_frequent_words == 3
    assert result.rows[1]["essential_frequent_words"] == "apel | pir"


def test_randomized_selection_preserves_coverage_and_essential_words():
    rng = random.Random(1729)
    tokenizer = IndonesianTokenizer()
    words = ["apel", "pir", "makan", "minum", "dan", "buku"]
    for _ in range(100):
        sentences = [
            set(rng.sample(words, rng.randrange(7))) for _ in range(rng.randrange(20))
        ]
        result = select_frequency_sentences(
            [note(i, " ".join(sorted(words))) for i, words in enumerate(sentences)],
            words,
            tokenizer,
        )
        expected = set().union(*sentences)
        assert set().union(*(sentences[i] for i in result.keep_ids)) == expected
        assert result.covered_words == result.covered_words_before == expected
        for i in result.keep_ids:
            assert sentences[i] - set().union(
                *(sentences[j] for j in result.keep_ids if j != i)
            )


@pytest.mark.parametrize("operation", [no_frequency_found, select_frequency_sentences])
def test_empty_frequency_or_missing_field_fails(operation):
    with pytest.raises(ValueError, match="no usable tokens"):
        operation([], ["!!!"], IndonesianTokenizer())
    with pytest.raises(ValueError):
        operation([{"noteId": 1, "fields": {}}], ["baca"], IndonesianTokenizer())


@pytest.mark.parametrize("dry_run", [True, False])
def test_selection_reports_and_refreshes_tags(client, tmp_path, dry_run):
    (tmp_path / "id_frequent_words.txt").write_text("baca\nmembaca\n")
    client.notes = [note(1, "Baca"), note(2, "baca"), note(3, "membaca")]
    result = run_frequency_selection(
        "test",
        "id",
        output_dir=tmp_path,
        report_path=tmp_path / "report.csv",
        client=client,
        dry_run=dry_run,
    )
    assert result.keep_ids == [1, 3]
    assert (tmp_path / "report.csv").is_file()
    assert client.tags == ([] if dry_run else [([2], "frequency_duplicate")])
    assert client.removed_tags == ([] if dry_run else [([1, 3], "frequency_duplicate")])


def test_no_frequency_tag_clears_when_resolved(client, tmp_path):
    (tmp_path / "id_frequent_words.txt").write_text("baca\n")
    client.notes = [note(1, "membaca"), note(2, "baca")]
    result = run_frequency_flag("test", "id", output_dir=tmp_path, client=client)
    assert result.note_ids == [1]
    assert client.tags == [([1], "no_frequency_found")]
    assert client.removed_tags == [([2], "no_frequency_found")]


def test_report_failure_prevents_tagging(client, tmp_path):
    (tmp_path / "id_frequent_words.txt").write_text("baca\n")
    client.notes = [note(1, "baca"), note(2, "baca")]
    with pytest.raises(OSError):
        run_frequency_selection(
            "test", "id", output_dir=tmp_path, report_path=tmp_path, client=client
        )
    assert client.tags == client.removed_tags == []
