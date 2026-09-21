import csv
import json
from dataclasses import replace

import pytest

from anki_insights import DedupConfig, export_csv, run_deduplication
from anki_insights.deduplicate import Deduplicator, dedup_texts
from tests.helpers import DummyTokenizer, note


def test_deduplicator_empty_note():
    dedup = Deduplicator(DummyTokenizer(), "Front")
    notes = [{"noteId": 1, "fields": {"Front": {"value": ""}}}]
    result = dedup.analyze(notes)
    assert result.keep_ids == []
    assert result.duplicate_ids == [1]
    assert result.rows[0]["status"] == "EMPTY"


def test_deduplicator_detects_duplicates():
    dedup = Deduplicator(DummyTokenizer(), "Front")
    notes = [
        {"noteId": 1, "fields": {"Front": {"value": "apple banana"}}},
        {"noteId": 2, "fields": {"Front": {"value": "banana apple"}}},
    ]
    result = dedup.analyze(notes)
    assert result.keep_ids == [1]
    assert result.duplicate_ids == [2]
    assert "banana" in result.seen_tokens
    assert "apple" in result.seen_tokens


def test_deduplicator_keeps_unique_note():
    dedup = Deduplicator(DummyTokenizer(), "Front")
    notes = [
        {"noteId": 1, "fields": {"Front": {"value": "apple"}}},
        {"noteId": 2, "fields": {"Front": {"value": "banana"}}},
    ]
    result = dedup.analyze(notes)
    assert result.keep_ids == [1, 2]
    assert result.duplicate_ids == []


def test_dedup_texts_returns_a_simple_result():
    result = dedup_texts(["apple banana", "banana apple"], tokenizer=DummyTokenizer())
    assert result.keep_ids == [1]
    assert result.duplicate_ids == [2]


def test_vocabulary_coverage_order_html_and_initial_seen():
    initial = {"known"}
    result = Deduplicator(DummyTokenizer()).analyze(
        [
            {"noteId": 1, "fields": {"Front": {"value": "<b>apple</b> known"}}},
            {"noteId": 2, "fields": {"Front": {"value": "banana"}}},
            {
                "noteId": 3,
                "fields": {
                    "Front": {"value": "apple banana"},
                    "Back": {"value": "new"},
                },
            },
        ],
        initial,
    )
    assert result.keep_ids == [1, 2]
    assert result.duplicate_ids == [3]
    assert result.seen_tokens == {"known", "apple", "banana"}
    assert initial == {"known"}
    assert result.rows[0]["text"] == "apple known"


def test_runner_exports_tags_and_cache(client, tmp_path):
    client.notes = [note(1, "apple"), note(2, "apple"), note(3, "pear")]
    report, cache = tmp_path / "report.csv", tmp_path / "cache.json"
    config = DedupConfig(
        "unused", "test", "Front", str(report), token_cache_path=str(cache)
    )
    result = run_deduplication(config, DummyTokenizer(), client=client)
    assert result.keep_ids == [1, 3]
    assert client.tags == [([2], "token_duplicate")]
    assert json.loads(cache.read_text()) == ["apple", "pear"]
    with report.open() as handle:
        assert [row["status"] for row in csv.DictReader(handle)] == [
            "KEEP",
            "DUPLICATE",
            "KEEP",
        ]
    client.notes = []
    run_deduplication(config, DummyTokenizer(), client=client)
    assert json.loads(cache.read_text()) == []


@pytest.mark.parametrize("preview", [False, True])
def test_cached_rerun_preserves_keepers_and_tags(client, tmp_path, preview):
    client.notes = [note(1, "makan"), note(2, "minum"), note(3, "makan minum")]
    config = DedupConfig(
        "unused",
        "Indonesian",
        "Front",
        str(tmp_path / "report.csv"),
        tag_duplicates=not preview,
        token_cache_path=str(tmp_path / "tokens.json"),
    )
    first = run_deduplication(config, DummyTokenizer(), client=client)
    assert first.keep_ids == [1, 2]
    assert first.duplicate_ids == [3]
    assert client.tags == ([] if preview else [([3], "token_duplicate")])

    applied = run_deduplication(
        replace(config, tag_duplicates=True), DummyTokenizer(), client=client
    )
    assert applied == first
    assert client.tags[-1] == ([3], "token_duplicate")


@pytest.mark.parametrize(
    "previous",
    ['["makan", "minum", "obsolete"]', '{"tokens": ["makan"]}', "invalid JSON"],
)
def test_existing_snapshot_does_not_seed_analysis(client, tmp_path, previous):
    cache = tmp_path / "tokens.json"
    cache.write_text(previous)
    client.notes = [note(1, "makan"), note(2, "minum"), note(3, "makan")]
    config = DedupConfig(
        "unused",
        "test",
        "Front",
        str(tmp_path / "report.csv"),
        token_cache_path=str(cache),
    )
    result = run_deduplication(config, DummyTokenizer(), client=client)
    assert result.keep_ids == [1, 2]
    assert result.duplicate_ids == [3]
    assert client.tags == [([3], "token_duplicate")]
    assert json.loads(cache.read_text()) == ["makan", "minum"]


@pytest.mark.parametrize(
    ("updated_notes", "kept", "duplicates", "tokens"),
    [
        ([note(2, "pir"), note(3, "apel")], [2, 3], [], ["apel", "pir"]),
        (
            [note(1, "pir"), note(2, "pir"), note(3, "apel")],
            [1, 3],
            [2],
            ["apel", "pir"],
        ),
        ([note(2, "pir")], [2], [], ["pir"]),
    ],
)
def test_cached_rerun_uses_current_note_evidence(
    client, tmp_path, updated_notes, kept, duplicates, tokens
):
    cache = tmp_path / "tokens.json"
    client.notes = [note(1, "apel"), note(2, "pir"), note(3, "apel")]
    config = DedupConfig(
        "unused",
        "test",
        "Front",
        str(tmp_path / "report.csv"),
        tag_duplicates=False,
        token_cache_path=str(cache),
    )
    run_deduplication(config, DummyTokenizer(), client=client)
    client.notes = updated_notes
    result = run_deduplication(config, DummyTokenizer(), client=client)
    assert result.keep_ids == kept
    assert result.duplicate_ids == duplicates
    assert json.loads(cache.read_text()) == tokens


def test_token_snapshot_can_be_reused_across_decks_and_tokenizers(client, tmp_path):
    class SurfaceTokenizer:
        def tokenize(self, text):
            return set(text.split())

    cache = tmp_path / "tokens.json"
    config = DedupConfig(
        "unused",
        "English",
        "Front",
        str(tmp_path / "report.csv"),
        token_cache_path=str(cache),
    )
    client.notes = [note(1, "AIR")]
    run_deduplication(config, DummyTokenizer(), client=client)
    # The same word has different meanings in English and Indonesian, and the
    # snapshot may also come from a different normalization strategy.
    client.notes = [note(2, "air"), note(3, "air")]
    result = run_deduplication(
        replace(config, deck_name="Indonesian"), SurfaceTokenizer(), client=client
    )
    assert result.keep_ids == [2]
    assert result.duplicate_ids == [3]
    assert client.tags == [([3], "token_duplicate")]


def test_runner_can_disable_tagging(client, tmp_path):
    client.notes = [note(1)]
    config = DedupConfig(
        "unused", "test", "Front", str(tmp_path / "report.csv"), tag_duplicates=False
    )
    assert run_deduplication(config, DummyTokenizer(), client=client).duplicate_ids == [
        1
    ]
    assert client.tags == []
    assert client.removed_tags == []


def test_rerun_clears_resolved_duplicate_tags(client, tmp_path):
    config = DedupConfig("unused", "test", "Front", str(tmp_path / "report.csv"))
    client.notes = [note(1, "apple"), note(2, "apple")]
    run_deduplication(config, DummyTokenizer(), client=client)
    assert client.tags == [([2], "token_duplicate")]
    client.notes = [note(1, "apple"), note(2, "pear")]
    result = run_deduplication(config, DummyTokenizer(), client=client)
    assert result.duplicate_ids == []
    assert client.removed_tags[-1] == ([1, 2], "token_duplicate")


def test_vocabulary_state_survives_fetch_boundaries(client, tmp_path):
    client.batch_size = 1
    client.notes = [note(1, "apple"), note(2, "banana"), note(3, "apple banana")]
    config = DedupConfig("unused", "test", "Front", str(tmp_path / "report.csv"))
    result = run_deduplication(config, DummyTokenizer(), client=client)
    assert result.keep_ids == [1, 2]
    assert result.duplicate_ids == [3]


def test_failed_report_write_preserves_previous_report(tmp_path):
    report = tmp_path / "report.csv"
    report.write_text("previous report")
    row = dedup_texts(["apple"], DummyTokenizer()).rows[0]

    def interrupted_rows():
        yield row
        raise OSError("interrupted report")

    with pytest.raises(OSError, match="interrupted report"):
        export_csv(interrupted_rows(), str(report))
    assert report.read_text() == "previous report"
    assert list(tmp_path.iterdir()) == [report]


def test_failed_cache_write_preserves_previous_tokens(client, tmp_path, monkeypatch):
    cache = tmp_path / "tokens.json"
    cache.write_text('["known"]')
    client.notes = [note(1, "apple")]
    config = DedupConfig(
        "unused",
        "test",
        "Front",
        str(tmp_path / "report.csv"),
        tag_duplicates=False,
        token_cache_path=str(cache),
    )

    def interrupted_json(data, handle, **kwargs):
        handle.write('["partial')
        raise OSError("interrupted cache")

    monkeypatch.setattr("anki_insights.deduplicate.json.dump", interrupted_json)
    with pytest.raises(OSError, match="interrupted cache"):
        run_deduplication(config, DummyTokenizer(), client=client)
    assert json.loads(cache.read_text()) == ["known"]
    assert not list(tmp_path.glob("*.tmp"))
    assert client.tags == []


def test_successful_writes_leave_no_temporary_files(client, tmp_path):
    client.notes = [note(1, "apple")]
    config = DedupConfig(
        "unused",
        "test",
        "Front",
        str(tmp_path / "report.csv"),
        token_cache_path=str(tmp_path / "tokens.json"),
    )
    run_deduplication(config, DummyTokenizer(), client=client)
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "report.csv",
        "tokens.json",
    ]


def test_batch_tokenizer_preserves_order_empty_fronts_and_vocabulary():
    class Batched(DummyTokenizer):
        def __init__(self):
            self.sizes = []

        def tokenize(self, text):
            raise AssertionError("Batch-capable tokenizers should use tokenize_many")

        def tokenize_many(self, texts):
            texts = list(texts)
            self.sizes.append(len(texts))
            return iter(
                set(text.lower().split()) if text else {"ignored_empty"}
                for text in texts
            )

    notes = [note(i, "apple known") for i in range(300)]
    notes[1] = note(1, "<b></b>")
    notes[255] = note(255, "banana")
    notes[256] = note(256, "apple banana")
    notes[257] = note(257, "<b>pear</b>", "ignore this back")
    initial = {"known"}
    tokenizer = Batched()
    actual = Deduplicator(tokenizer).analyze(iter(notes), initial)
    expected = Deduplicator(DummyTokenizer()).analyze(notes, initial)
    assert actual == expected
    assert tokenizer.sizes == [256, 44]
    assert actual.keep_ids == [0, 255, 257]
    assert "ignored_empty" not in actual.seen_tokens
    assert initial == {"known"}


@pytest.mark.parametrize("extra", [False, True])
def test_batch_tokenizer_failure_preserves_report_and_collection(
    client, tmp_path, extra
):
    class Incomplete(DummyTokenizer):
        def tokenize_many(self, texts):
            return [set()] * (len(list(texts)) + 1 if extra else 0)

    client.notes = [note(1, "apple")]
    report = tmp_path / "report.csv"
    report.write_text("previous report")
    config = DedupConfig("unused", "test", "Front", str(report))
    with pytest.raises(ValueError, match="zip"):
        run_deduplication(config, Incomplete(), client=client)
    assert report.read_text() == "previous report"
    assert client.tags == []
