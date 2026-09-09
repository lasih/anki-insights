import json

import pytest

from anki_insights import analyze_deck, write_report
from anki_insights.collection import load_notes, snapshot_notes, validate_notes
from anki_insights.text import count_words, visible_text


class Words:
    def tokenize(self, text):
        return set(text.lower().split())


def note(note_id, front, back="translation"):
    return {
        "noteId": note_id,
        "fields": {"Front": {"value": front}, "Back": {"value": back}},
    }


def test_reference_coverage_exact_groups_and_greedy_novelty():
    report = analyze_deck(
        [
            note(1, "apple banana"),
            note(2, "APPLE BANANA"),
            note(3, "banana cherry"),
            note(4, "apple cherry"),
        ],
        Words(),
        reference_notes=[note(9, "apple")],
    )
    assert report.vocabulary_size == 3
    assert report.covered_vocabulary == 1
    assert report.novel_vocabulary == ["banana", "cherry"]
    assert report.exact_groups == [[1, 2]]
    assert report.notes[0].new_tokens == ["banana"]
    assert report.notes[2].new_tokens == ["cherry"]
    assert report.deduplication.keep_ids == [1, 3]
    assert report.deduplication.duplicate_ids == [2, 4]
    assert report.token_frequency == {"apple": 3, "banana": 3, "cherry": 2}


def test_quality_flags_and_repeated_word_length():
    report = analyze_deck(
        [note(1, "one one one", "one one one"), note(2, "", "")], Words(), max_words=2
    )
    assert report.notes[0].word_count == 3
    assert report.notes[0].issues == ["long_prompt", "identical_sides"]
    assert report.notes[1].issues == ["empty_text", "missing_translation"]


def test_mandarin_audio_can_live_in_another_field():
    from anki_insights import MandarinTokenizer

    notes = [note(1, "我学习中文"), note(2, "我学习中文")]
    notes[1]["fields"]["Audio"] = {"value": "[sound:study.mp3]"}
    report = analyze_deck(notes, MandarinTokenizer(), language="zh")
    assert "missing_audio" in report.notes[0].issues
    assert "missing_audio" not in report.notes[1].issues
    assert report.notes[0].word_count > 1


def test_empty_report_is_serializable():
    report = analyze_deck([], Words())
    assert report.vocabulary_size == 0
    assert json.loads(json.dumps(report.to_dict()))["schema_version"] == 1


def test_html_report_escapes_untrusted_note_content(tmp_path):
    report = analyze_deck(
        [note(1, "&lt;img src=x onerror=alert(1)&gt;", "<script>bad()</script>")],
        Words(),
        title="</title><script>bad()</script>",
    )
    paths = write_report(report, tmp_path)
    html = (tmp_path / "index.html").read_text()
    assert "<script>bad()</script>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "Content-Security-Policy" in html
    assert json.loads((tmp_path / "insights.json").read_text())["total_notes"] == 1
    assert set(paths) == {"html", "json", "csv"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hello<br>world", "hello world"),
        ("<div>one</div><div>two</div>", "one two"),
        ("&lt;word&gt; &amp; text", "<word> & text"),
        ("A<script>hidden()</script><style>.x{}</style>B", "AB"),
        ("{{c1::学习::study}} [sound:x.mp3] 中文", "学习 中文"),
        ("<b>hello</b>", "hello"),
    ],
)
def test_visible_text(raw, expected):
    assert visible_text(raw) == expected


def test_count_words_counts_occurrences():
    assert count_words("one one<br>one") == 3
    assert count_words("学习 学习 学习", "zh") == 3


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        [1],
        [{"noteId": True, "fields": {}}],
        [note(1, "x"), note(1, "y")],
        [{"noteId": 1, "fields": {"Front": "x"}}],
    ],
)
def test_invalid_input_rejected(bad):
    with pytest.raises(ValueError):
        validate_notes(bad)


def test_missing_field_is_an_error_not_all_duplicates():
    with pytest.raises(ValueError, match="Missing required fields"):
        analyze_deck([note(1, "x")], Words(), front_field="typo")


def test_snapshot_roundtrip(tmp_path):
    notes = [note(1, "你好")]
    path = snapshot_notes(notes, str(tmp_path), "export")
    assert load_notes(path) == notes


@pytest.mark.parametrize(
    ("suffix", "text"),
    [
        ("csv", "Front,Back\n你好,hello\n"),
        ("tsv", "Front\tBack\n你好\thello\n"),
        ("txt", "你好\n"),
    ],
)
def test_offline_import(tmp_path, suffix, text):
    path = tmp_path / f"notes.{suffix}"
    path.write_text(text, encoding="utf-8")
    assert load_notes(path)[0]["fields"]["Front"]["value"] == "你好"


def test_malformed_csv_rejected(tmp_path):
    path = tmp_path / "notes.csv"
    path.write_text("Front,Back\none,two,three\n")
    with pytest.raises(ValueError, match="column count"):
        load_notes(path)
