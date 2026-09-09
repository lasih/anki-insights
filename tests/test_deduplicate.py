import csv
from pathlib import Path

from anki_insights.deduplicate import Deduplicator, ReportRow, dedup_texts, export_csv


class DummyTokenizer:
    def tokenize(self, text: str) -> set[str]:
        return set(text.lower().split())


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


def test_dedup_texts_with_custom_field():
    result = dedup_texts(
        ["hello world", "world hello"],
        tokenizer=DummyTokenizer(),
        front_field="Custom",
    )
    assert result.keep_ids == [1]
    assert result.duplicate_ids == [2]


def test_export_csv_writes_header_and_rows(tmp_path: Path):
    rows: list[ReportRow] = [
        {
            "order": 1,
            "note_id": 1,
            "status": "KEEP",
            "text": "hello",
            "tokens": "hello",
            "new_tokens": "hello",
        },
        {
            "order": 2,
            "note_id": 2,
            "status": "DUPLICATE",
            "text": "world",
            "tokens": "world",
            "new_tokens": "",
        },
    ]
    path = str(tmp_path / "report.csv")
    export_csv(rows, path)

    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        data = list(reader)

    assert len(data) == 2
    assert data[0]["note_id"] == "1"
    assert data[0]["status"] == "KEEP"
    assert data[1]["status"] == "DUPLICATE"


def test_export_csv_escapes_formula_injection(tmp_path: Path):
    rows: list[ReportRow] = [
        {
            "order": 1,
            "note_id": 1,
            "status": "KEEP",
            "text": "=cmd|' /C calc'!A0",
            "tokens": "=cmd",
            "new_tokens": "=cmd",
        },
    ]
    path = str(tmp_path / "report.csv")
    export_csv(rows, path)

    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        data = list(reader)

    assert data[0]["text"].startswith("'=")
    assert data[0]["tokens"].startswith("'=")
