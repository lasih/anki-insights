from unittest.mock import Mock

import pytest

from anki_insights import count_words, less_than_words, over_words, run_word_flag
from tests.helpers import note


@pytest.mark.parametrize(
    ("front", "count"),
    [
        ("", 0),
        (" \n\t ", 0),
        ("one one one", 3),
        ("one\n two\tthree", 3),
        ("<div>one</div><div>two<br>three</div>", 3),
        ("hel<b>lo</b> world", 2),
        ("one&nbsp;two &amp; three", 3),
        ("<script>lots of hidden words</script><style>hidden css words</style>one", 1),
        ('<img src="many words.jpg">[sound:many words.mp3]', 0),
        ("one[sound:clip.mp3]two", 2),
        ('one<img src="image.png">two', 2),
        ("... — !!!", 0),
        ("don't mother-in-law 123", 3),
        ("你好世界", 1),
        ("&lt;hello&gt; world", 2),
        ("<!-- hidden words -->hello", 1),
    ],
)
def test_count_visible_words(front, count):
    assert count_words(front) == count


def test_strict_thresholds_front_only_and_repeated_words():
    notes = [
        note(1),
        note(2, "one", "a much longer back field"),
        note(3, "one one"),
        note(4, "one two three"),
        {"noteId": 5, "fields": {"Back": {"value": "back only"}}},
    ]
    assert less_than_words(iter(notes), 2) == [1, 2, 5]
    assert over_words(iter(notes), 2) == [4]
    assert less_than_words(notes, 0) == []
    assert over_words(notes, 0) == [2, 3, 4]


def test_custom_front_field():
    notes = [{"noteId": 1, "fields": {"Expression": {"value": "one two three"}}}]
    assert over_words(notes, 2, "Expression") == [1]


@pytest.mark.parametrize("n", [-1, 1.5, True, "2"])
@pytest.mark.parametrize("select", [less_than_words, over_words])
def test_invalid_threshold(select, n):
    with pytest.raises(ValueError, match="non-negative integer"):
        select([], n)


@pytest.mark.parametrize(
    ("mode", "ids", "tag"),
    [
        ("less_than", [1], "less_than_2_words"),
        ("over", [3], "over_2_words"),
    ],
)
@pytest.mark.parametrize("dry_run", [False, True])
def test_flag_runner(client, mode, ids, tag, dry_run):
    client.notes = [note(1, "one"), note(2, "one two"), note(3, "one two three")]
    result = run_word_flag("French::Phrases", 2, mode, client=client, dry_run=dry_run)
    assert result.note_ids == ids
    assert result.total == 3
    assert result.tag == tag
    assert client.queries == ['deck:"French::Phrases"']
    assert client.tags == ([] if dry_run else [(ids, tag)])
    assert client.created == []


def test_empty_deck(client):
    assert run_word_flag("empty", 3, "less_than", client=client).note_ids == []
    assert client.tags == []


@pytest.mark.parametrize(("n", "mode"), [(-1, "over"), (2, "invalid")])
def test_runner_validates_before_access(client, n, mode):
    with pytest.raises(ValueError):
        run_word_flag("deck", n, mode, client=client)
    assert client.queries == []


@pytest.mark.parametrize(
    ("language", "module", "front", "expected"),
    [
        ("zh", "jieba", "你好世界你好", 3),
        ("ja", "sudachipy", "猫、猫", 2),
        ("vi", "underthesea", "học sinh học sinh", 2),
        ("en", "spacy", "apple apple apple", 3),
        ("fr", "spacy", "bonjour bonjour", 2),
        ("es", "spacy", "hola hola", 2),
        ("id", "spacy", "saya saya", 2),
    ],
)
def test_language_word_count_preserves_repetitions(language, module, front, expected):
    pytest.importorskip(module)
    assert count_words(front, language=language) == expected


def test_mandarin_filters_use_segmentation_and_only_front(client):
    pytest.importorskip("jieba")
    client.notes = [
        note(1, "<b>你好</b>世界你好", "many back words here"),
        note(2, "你好"),
    ]
    assert less_than_words(client.notes, 3, language="zh") == [2]
    assert over_words(client.notes, 2, language="zh") == [1]
    result = run_word_flag("Mandarin", 2, "over", language="zh", client=client)
    assert result.note_ids == [1]
    assert client.tags == [([1], "over_2_words")]


def test_segmenter_is_loaded_once_per_analysis(monkeypatch):
    build = Mock(return_value=lambda text: len(text.split()))
    monkeypatch.setattr("anki_insights.prune.build_word_counter", build)
    assert over_words(
        [note(1, "one two"), note(2, "three four")], 1, language="en"
    ) == [1, 2]
    build.assert_called_once_with("en")


def test_invalid_language_fails_before_contacting_anki(client):
    with pytest.raises(ValueError, match="Unsupported language"):
        run_word_flag("test", 2, "over", language="unsupported", client=client)
    assert client.queries == client.tags == []


def test_flag_runner_streams_multiple_batches(client, monkeypatch):
    client.batch_size = 2
    client.notes = [note(i, "one two three") for i in range(5)]
    get_notes = Mock(wraps=client.get_notes)
    monkeypatch.setattr(client, "get_notes", get_notes)
    result = run_word_flag("test", 2, "over", client=client)
    assert result.note_ids == list(range(5))
    assert result.total == 5
    assert [call.args[0] for call in get_notes.call_args_list] == [[0, 1], [2, 3], [4]]
