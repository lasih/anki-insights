import csv
import json

from anki_insights import DedupConfig, run_deduplication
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
    assert json.loads(cache.read_text()) == ["apple", "pear"]


def test_runner_can_disable_tagging(client, tmp_path):

    client.notes = [note(1)]
    config = DedupConfig(
        "unused", "test", "Front", str(tmp_path / "report.csv"), tag_duplicates=False
    )
    assert run_deduplication(config, DummyTokenizer(), client=client).duplicate_ids == [
        1
    ]
    assert client.tags == []


def test_vocabulary_state_survives_fetch_boundaries(client, tmp_path):

    client.batch_size = 1
    client.notes = [note(1, "apple"), note(2, "banana"), note(3, "apple banana")]
    config = DedupConfig("unused", "test", "Front", str(tmp_path / "report.csv"))
    result = run_deduplication(config, DummyTokenizer(), client=client)
    assert result.keep_ids == [1, 2]
    assert result.duplicate_ids == [3]
