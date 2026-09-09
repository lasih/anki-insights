import pytest

from anki_insights import plan_study
from tests.test_insights import Words, note


def test_plan_builds_a_sequence_from_familiar_vocabulary():
    result = plan_study(
        [
            note(1, "apple banana cherry"),
            note(2, "apple banana"),
            note(3, "apple"),
            note(4, "too many new words"),
        ],
        [note(10, "apple")],
        Words(),
    )
    assert [item.note_id for item in result.items] == [2, 1]
    assert [item.new_tokens for item in result.items] == [["banana"], ["cherry"]]
    assert result.initial_vocabulary_size == 1
    assert result.introduced_tokens == ["banana", "cherry"]
    assert result.remaining_candidates == 2


def test_plan_limits_and_missing_translation():
    result = plan_study(
        [note(1, "apple", ""), note(2, "banana"), note(3, "cherry")],
        [],
        Words(),
        limit=1,
    )
    assert [item.note_id for item in result.items] == [2]


def test_plan_can_start_from_empty_reference():
    assert plan_study([note(1, "apple")], [], Words()).items[0].new_tokens == ["apple"]


def test_plan_rejects_invalid_limits():
    with pytest.raises(ValueError):
        plan_study([], [], Words(), max_new_tokens=0)
