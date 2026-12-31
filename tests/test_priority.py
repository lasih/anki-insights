"""Exercise both priority settings through real deck workflows without Anki."""

import json

import pytest

from anki_insights import anki, config, runner, workflows
from anki_insights.frequency.plan import OVERFLOW, PROTECTED
from anki_insights.frequency.quality import Preferences
from anki_insights.priority import PriorityTags


def note(nid, front, *tags):
    return {
        "noteId": nid,
        "tags": list(tags),
        "fields": {
            "Front": {"value": front},
            "Back": {"value": "Translation"},
            "Pinyin": {"value": "manual"},
        },
    }


@pytest.fixture
def writes(mock_actions):
    calls = []

    def record(action, **params):
        calls.append((action, params))

    mock_actions(record)
    return calls


@pytest.mark.parametrize(
    "value",
    [None, False, [], {"unknown": True}, {"protected": 1}, {"foundation": "false"}],
)
def test_bad_options_rejected_at_both_levels(value):
    with pytest.raises(config.ConfigError, match="priority_tags"):
        config.parse_workflow({"decks": {"a": "A"}, "priority_tags": value})
    with pytest.raises(config.ConfigError, match="priority_tags"):
        config.parse_workflow({"decks": {"a": {"name": "A", "priority_tags": value}}})


def test_workflow_inheritance_and_deck_isolation(tmp_path, monkeypatch, writes):
    workflow = config.parse_workflow(
        {
            "priority_tags": {"foundation": False},
            "decks": {
                "a": "A",
                "b": {"name": "B", "priority_tags": {"protected": False}},
                "c": {"name": "C", "priority_tags": {"foundation": True}},
            },
            "steps": [config.UPDATE_DUPLICATE_TAGS],
        }
    )

    def read(deck):
        base = {"A": 0, "B": 10, "C": 20}[deck]
        return [
            note(base + 1, "a b"),
            note(base + 2, "a", "foundation"),
            note(base + 3, "b", "protected"),
        ]

    monkeypatch.setattr(anki, "notes_in_deck", read)
    assert runner.run_workflow(workflow, output=tmp_path, dry_run=False) == 0
    assert [params["notes"] for _, params in writes] == [[2], [12, 13], [21]]


def test_priority_before_chronology_and_repeated_runs(tmp_path, writes):
    notes = [
        note(1, "two one"),
        note(2, "one three"),
        note(3, "three"),
        note(4, "one", "FOUNDATION", "!DUPLICATED"),
        note(5, "one", "protected", "!duplicated"),
        note(6, "two", "Protected"),
        note(7, "three", "foundation::possible"),
        note(8, "<br>", "foundation", "!DUPLICATED"),
        note(9, "two", "Foundation"),
        note(10, "four", "protected"),
        note(11, "four one"),
        note(12, "one", "Advanced", "!DUPLICATED"),
    ]

    def run(preview):
        return workflows.process(
            "A",
            "plain",
            tmp_path,
            dry_run=preview,
            notes=notes[::-1],
            steps=[config.UPDATE_DUPLICATE_TAGS, config.EXPORT_VOCABULARY],
        )

    preview = run(True)
    assert not writes and not list(tmp_path.iterdir())
    assert run(False) == preview
    assert writes == [
        ("addTags", {"notes": [1, 3, 7, 11], "tags": "!DUPLICATED"}),
        ("removeTags", {"notes": [5, 4, 8, 12], "tags": "!DUPLICATED"}),
    ]
    assert (tmp_path / "plain_words.txt").read_text().split() == [
        "four",
        "one",
        "three",
        "two",
    ]
    for action, params in writes:
        for i in params["notes"]:
            tags = notes[i - 1]["tags"]
            if action == "addTags":
                tags.append(params["tags"])
            else:
                tags[:] = [t for t in tags if t.casefold() != "!duplicated"]
    writes.clear()
    assert run(False)["duplicates"] == 4
    assert not writes


@pytest.mark.parametrize(
    "foundation,protected,kept",
    [
        (True, True, {1, 2, 4, 5}),
        (True, False, {2, 4, 5}),
        (False, True, {1, 3, 5}),
        (False, False, {3, 5}),
    ],
)
def test_frequency_keeps_enabled_tags_and_legacy_protection(
    tmp_path, writes, foundation, protected, kept
):
    notes = [
        note(1, "outside", "protected"),
        note(2, "a long phrase", "FoUndaTion", OVERFLOW),
        note(3, "a b"),
        note(4, "b", "foundation"),
        note(5, "outside", PROTECTED),
    ]
    result = workflows.process(
        "A",
        "plain",
        tmp_path,
        notes=notes,
        steps=[config.MINIMIZE],
        source_words=["a", "b"],
        priority_tags=PriorityTags(foundation, protected),
    )
    summary, *rows = map(
        json.loads, (tmp_path / "plain_frequency.jsonl").read_text().splitlines()
    )
    assert summary["summary"] == result["frequency"]
    assert summary["summary"]["foundation"] == 2 * foundation
    assert {r["note_id"] for r in rows if r["selected"]} == kept
    assert all(p["tags"] == OVERFLOW for _, p in writes)
    if foundation:
        assert rows[1]["reason"] == "foundation"
        assert ("removeTags", {"notes": [2], "tags": OVERFLOW}) in writes


def test_late_foundation_counts_once_across_batches(tmp_path, writes):
    notes = [note(i, "red") for i in range(1, 502)]
    notes[-1]["tags"] = ["protected", "foundation"]
    result = workflows.process(
        "A",
        "plain",
        tmp_path,
        notes=notes,
        steps=[config.MINIMIZE],
        source_words=["red"],
        frequency_selection=Preferences(minimum_coverage=2),
    )
    assert result["frequency"]["selected"] == 2
    assert result["frequency"]["protected"] == 1
    assert writes == [("addTags", {"notes": list(range(2, 501)), "tags": OVERFLOW})]


@pytest.mark.parametrize("enabled,updated", [(True, [2]), (False, [1, 2])])
def test_foundation_fields_stay_unchanged_even_without_dedup(
    tmp_path, writes, enabled, updated
):
    workflows.process(
        "Mandarin",
        "zh",
        tmp_path,
        notes=[note(1, "你好", "foundation"), note(2, "你好", "protected")],
        steps=[config.REGENERATE_NOTE_FIELDS],
        priority_tags=PriorityTags(foundation=enabled),
    )
    assert [p["note"]["id"] for _, p in writes] == updated


def test_advanced_priority_and_overlapping_tags(tmp_path, writes):
    notes = [
        note(1, "red", "advanced::draft"),
        note(2, "red", "ADVANCED"),
        note(3, "red", "advanced", "foundation"),
        note(4, "red", "protected", "foundation", "advanced"),
    ]
    workflows.process(
        "A",
        "plain",
        tmp_path,
        notes=notes,
        steps=[config.MINIMIZE],
        source_words=["red"],
    )
    summary, *rows = map(
        json.loads, (tmp_path / "plain_frequency.jsonl").read_text().splitlines()
    )
    assert [r["reason"] for r in rows] == [
        "redundant",
        "advanced",
        "foundation",
        "protected",
    ]
    assert summary["summary"]["protected"] == 3
    assert summary["summary"]["advanced"] == 1
    assert config.parse_priority_tags({"advanced": False}).classify(
        ["advanced"]
    ) == PriorityTags().classify([])
