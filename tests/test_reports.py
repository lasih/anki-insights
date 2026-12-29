"""Report failures should preserve existing files and stop pending maintenance."""

import pytest

from anki_insights import config, workflows
from anki_insights.reports import write_report


def test_interrupted_report_preserves_previous_version(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("original\n", encoding="utf-8")

    def lines():
        yield "partial\n"
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        write_report(path, lines())
    assert path.read_text(encoding="utf-8") == "original\n"
    assert list(tmp_path.iterdir()) == [path]


def test_atomic_write_follows_report_symlink(tmp_path):
    target = tmp_path / "target"
    alias = tmp_path / "report"
    alias.symlink_to(target)
    write_report(alias, ["café\n"])
    assert alias.is_symlink() and target.read_text(encoding="utf-8") == "café\n"


def test_failed_report_stops_pending_tag_writes(tmp_path, monkeypatch):
    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(workflows, "write_report", fail)
    notes = [
        {
            "noteId": nid,
            "tags": [],
            "fields": {"Front": {"value": "hi"}, "Back": {"value": "hola"}},
        }
        for nid in (1, 2)
    ]
    with pytest.raises(OSError, match="disk full"):
        workflows.process(
            "A", "plain", tmp_path, steps=config.DEFAULT_STEPS, notes=notes
        )
