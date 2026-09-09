import json

from anki_insights.utils import ensure_dir, now_ts, save_json


def test_now_ts_format():
    ts = now_ts()
    parts = ts.split("_")
    assert len(parts) == 3  # date, time, microseconds
    assert len(parts[0]) == 10  # YYYY-MM-DD
    assert len(parts[1]) == 8  # HH-MM-SS


def test_now_ts_unique_within_loop():
    timestamps = {now_ts() for _ in range(10)}
    assert len(timestamps) == 10


def test_save_json_roundtrip(tmp_path):
    path = str(tmp_path / "data.json")
    data = {"key": "value", "nested": [1, 2, 3]}
    save_json(path, data)
    with open(path, encoding="utf-8") as fh:
        loaded = json.load(fh)
    assert loaded == data


def test_ensure_dir_creates_nested(tmp_path):
    path = str(tmp_path / "a" / "b" / "c")
    ensure_dir(path)
    assert (tmp_path / "a" / "b" / "c").is_dir()


def test_ensure_dir_idempotent(tmp_path):
    path = str(tmp_path / "existing")
    ensure_dir(path)
    ensure_dir(path)  # should not raise
    assert (tmp_path / "existing").is_dir()


def test_atomic_json_failure_preserves_previous_file(tmp_path):
    import pytest

    path = tmp_path / "data.json"
    path.write_text('{"old": true}')
    with pytest.raises(TypeError):
        save_json(str(path), {"bad": object()})
    assert path.read_text() == '{"old": true}'
    assert list(tmp_path.iterdir()) == [path]


def test_search_term_and_safe_filename():
    from anki_insights.utils import safe_filename, search_term

    assert search_term("deck", 'My "Deck"') == 'deck:"My \\"Deck\\""'
    assert search_term("deck", "*") == 'deck:"\\*"'
    assert "/" not in safe_filename("../../outside")
    assert safe_filename("...") == "deck"
