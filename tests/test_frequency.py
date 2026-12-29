"""Small optimality checks and offline integration tests for frequency selection."""

import itertools
import json
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

from anki_insights import anki, cli, config, workflows
from anki_insights.frequency.plan import OVERFLOW, PROTECTED, REVIEW
from anki_insights.frequency.quality import Preferences
from anki_insights.frequency.selection import Candidate, select

STEPS = [config.MINIMIZE]


def note(nid, text, *tags):
    return {
        "noteId": nid,
        "tags": list(tags),
        "fields": {"Front": {"value": text}, "Back": {"value": "translation"}},
    }


def test_exact_cover_beats_greedy_and_respects_budget():
    notes = [
        Candidate(i, tuple(group))
        for i, group in enumerate(["abcd", "abe", "cdf", "e", "f"])
    ]
    exact = select(notes)
    assert exact.exact and exact.kept == {1, 2}
    for budget in (0, 1):
        greedy = select(notes, search_budget=budget)
        assert not greedy.exact
        assert set(greedy.retained) == set("abcdef")
        assert all(
            any(greedy.retained[w] == 1 for w in notes[i].words) for i in greedy.kept
        )


def test_small_multicovers_match_exhaustive_search():
    rng = random.Random(12)
    for _ in range(120):
        notes = [
            Candidate(
                nid,
                tuple(w for w in "abcd" if rng.randrange(2)),
                (rng.randrange(2), rng.randrange(6)),
                rng.randrange(6) == 0,
            )
            for nid in range(8)
        ]
        k = rng.randint(1, 3)
        protected = {n.note_id for n in notes if n.protected}
        counts = Counter(w for n in notes for w in n.words)
        goal = Counter({w: min(n, k) for w, n in counts.items()})

        def covers(group, protected=protected, goal=goal):
            return protected <= {n.note_id for n in group} and goal <= Counter(
                w for n in group for w in n.words
            )

        def score(group):
            return (
                len(group),
                tuple(map(sum, zip(*(n.cost for n in group)))),
                tuple(n.note_id for n in group),
            )

        best = min(
            score(group)
            for size in range(9)
            for group in itertools.combinations(notes, size)
            if covers(group)
        )
        rng.shuffle(notes)
        result = select(notes, k)
        assert result.exact
        assert tuple(sorted(result.kept)) == best[-1]


def test_components_can_be_solved_separately():
    notes = [
        Candidate(10 * i + j, tuple(f"{i}{w}" for w in group))
        for i in range(70)
        for j, group in enumerate(("abc", "ac", "b"))
    ]
    result = select(notes)
    assert result.exact and result.kept == set(range(0, 700, 10))


@pytest.mark.parametrize(
    "data",
    [
        {"minimum_coverage": 0},
        {"minimum_coverage": True},
        {"prefer_reviewed_cards": 1},
        {"language_variants": {"en": "es-MX"}},
        {"unknown": 2},
        None,
    ],
)
def test_bad_options(data):
    with pytest.raises(config.ConfigError):
        config.parse_workflow({"decks": {"a": "A"}, "frequency_selection": data})


def test_opt_in_and_conflicting_taggers():
    assert config.MINIMIZE not in config.parse_workflow({"decks": {"a": "A"}}).steps
    with pytest.raises(config.ConfigError):
        config.parse_workflow(
            {"decks": {"a": "A"}, "steps": [config.MINIMIZE, "duplicates"]}
        )


def test_tag_diff_protection_review_and_repeat(monkeypatch, tmp_path):
    notes = [
        note(1, "honor", "existing", REVIEW.upper()),
        note(2, "colour honour", OVERFLOW.upper()),
        note(3, "color sky", OVERFLOW),
        note(4, "unrelated", PROTECTED.upper(), OVERFLOW),
        note(5, "colour", OVERFLOW),
    ]
    args = {
        "notes": notes,
        "steps": STEPS,
        "source_words": ["sky", "honour", "colour", "missing"],
    }
    output = tmp_path / "out"
    preview = workflows.process("Test", "en", output, dry_run=True, **args)
    assert not output.exists()
    calls = []

    def write(action, *, notes, tags):
        assert action in {"addTags", "removeTags"}
        assert tags in {OVERFLOW, REVIEW}
        calls.append((action, tags, notes))
        for nid in notes:
            tagged = collection[nid]["tags"]
            if action == "addTags":
                tagged.append(tags)
            else:
                tagged[:] = [t for t in tagged if t.casefold() != tags]

    collection = {n["noteId"]: n for n in notes}
    monkeypatch.setattr(anki, "call", write)
    assert workflows.process("Test", "en", output, **args) == preview
    assert [n["tags"] for n in notes] == [
        ["existing", OVERFLOW],
        [],
        [REVIEW],
        [PROTECTED.upper()],
        [OVERFLOW],
    ]
    assert (output / "en_missing.txt").read_text() == "missing\n"
    report = [
        json.loads(row)
        for row in (output / "en_frequency.jsonl").read_text().splitlines()
    ]
    assert report[0]["summary"] == preview["frequency"]
    assert report[1]["matches"] == []
    assert report[2]["depends_on_note"] == ["colour", "honour"]
    assert report[3]["reason"] == "mandatory"
    assert report[3]["matches"] == report[3]["depends_on_note"] == ["sky"]
    assert report[3]["review"] == ["color → colour"]
    assert report[4]["reason"] == "protected"
    calls.clear()
    result = workflows.process("Test", "en", output, **args)
    assert not calls and not result["frequency"]["tag_changes"]


def test_minimum_counts_notes_and_reports_unavailable_coverage(tmp_path, monkeypatch):
    notes = [note(1, "a a a"), note(2, "a b"), note(3, "a b"), note(4, "c")]
    calls = []
    monkeypatch.setattr(anki, "call", lambda action, **params: calls.append(params))
    res = workflows.process(
        "A",
        "plain",
        tmp_path,
        notes=notes,
        steps=STEPS,
        source_words=["a", "b", "c", "d"],
        frequency_selection=Preferences(minimum_coverage=2),
    )
    assert calls == [{"notes": [1], "tags": OVERFLOW}]
    assert res["frequency"]["shortfalls"] == {"c": 1}
    assert res["frequency"]["selected"] == 3
    assert (tmp_path / "plain_missing.txt").read_text() == "d\n"


def test_action_only_no_flips_and_batched_tag_writes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data = {
        "decks": {"a": "A", "b": "B"},
        "flip_pairs": [["a", "b"]],
        "word_lists": "lists.json",
    }
    Path("workflow.json").write_text(json.dumps(data))
    Path("lists.json").write_text(json.dumps({"a": "words", "b": "words"}))
    Path("words").write_text("one\ntwo")
    monkeypatch.setattr(
        anki,
        "iter_notes_in_deck",
        lambda _: (note(i, "one two") for i in range(1, 1003)),
    )
    calls = []

    def write(action, *, notes, tags):
        assert action == "addTags" and tags == OVERFLOW
        calls.append(notes)

    monkeypatch.setattr(anki, "call", write)
    monkeypatch.setattr(sys, "argv", ["anki-insights", "--minimize"])
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 0
    assert [len(g) for g in calls] == [500, 500, 1] * 2
    assert calls[0][0] == 2
    assert not list(Path("vocabulary").glob("*_words.txt"))


@pytest.mark.parametrize("bad", ["empty", "collision", "missing"])
def test_workflow_preflight_stops_before_flips(tmp_path, monkeypatch, bad):
    monkeypatch.chdir(tmp_path)
    data = {
        "decks": {"a": "A", "b": "B"},
        "flip_pairs": [["a", "b"]],
        "word_lists": "lists.json",
        "steps": STEPS,
    }
    Path("lists.json").write_text(
        json.dumps(
            {"a": "valid", "b": "b_frequency.jsonl" if bad == "collision" else "other"}
        )
    )
    Path("valid").write_text("one")
    if bad == "empty":
        Path("other").touch()
    if bad == "collision":
        Path("b_frequency.jsonl").write_text("original")
    workflow = config.parse_workflow(data)
    assert (
        cli.run(cli.parser(workflow).parse_args(["--output", "."]), workflow=workflow)
        == 1
    )
    assert not Path("a_missing.txt").exists()


def test_selection_rechecks_before_tagging_after_incomplete_stream(
    tmp_path, monkeypatch
):
    def stream(deck):
        for i in range(501):
            yield note(i, "a")
        raise anki.AnkiError("incomplete")

    monkeypatch.setattr(anki, "iter_notes_in_deck", stream)
    with pytest.raises(anki.AnkiError):
        workflows.process("A", "plain", tmp_path, steps=STEPS, source_words=["a"])
    assert not list(tmp_path.iterdir())


def test_prioritise_reviewed_notes_then_stable_ids(tmp_path, monkeypatch):
    def call(action, **params):
        if action == "findCards":
            assert "prop:reps>0" in params["query"]
            return [23, 24]
        assert action == "addTags" and params == {"tags": OVERFLOW, "notes": [1, 3]}

    notes = [dict(note(i, "cat"), cards=[21 + i]) for i in (3, 1, 2)]
    monkeypatch.setattr(anki, "call", call)
    workflows.process(
        "A", "plain", tmp_path, steps=STEPS, source_words=["cat"], notes=notes
    )


@pytest.mark.parametrize(
    "lang,text,target",
    [
        ("en", "They allowed it.", "allow"),
        ("es", "Platiqué ayer.", "platicar"),
        ("ru", "Читаю кни́ги.", "книга"),
        ("zh", "我喜欢学习中文", "学习"),
        ("id", "Dia membaca.", "baca"),
    ],
)
def test_coverage_agrees_with_language_comparisons(tmp_path, lang, text, target):
    notes = [note(1, text), note(2, "")]
    kwargs = {"notes": notes, "source_words": [target, "xyzabc"], "dry_run": True}
    normal = workflows.process("A", lang, tmp_path, steps=[], **kwargs)
    result = workflows.process("A", lang, tmp_path, steps=STEPS, **kwargs)
    assert normal["missing"] == result["missing"] == 1
    assert result["frequency"]["selected"] == result["frequency"]["overflow"] == 1


@pytest.mark.parametrize(
    "lang, fronts, targets, warning",
    [
        ("es", ["vídeo", "video"], ["video"], "vídeo → video"),
        ("es", ["zumo de fruta", "jugo de fruta"], ["fruta"], "zumo → jugo"),
        (
            "en",
            ["honnour cat", "cat"],
            ["cat", "honour"],
            "possible typo: honnour → honour",
        ),
    ],
)
def test_prefer_clean_matches_and_review_when_forced(
    lang, fronts, targets, warning, tmp_path, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        anki, "call", lambda action, **params: calls.append((action, params))
    )
    args = {"steps": STEPS, "source_words": targets}
    notes = [note(i + 1, text) for i, text in enumerate(fronts)]
    workflows.process("Test", lang, tmp_path, notes=notes, **args)
    assert calls == [("addTags", {"notes": [1], "tags": OVERFLOW})]
    calls.clear()
    result = workflows.process("Test", lang, tmp_path, notes=notes[:1], **args)
    assert calls == [("addTags", {"notes": [1], "tags": REVIEW})]
    assert result["problems"] == [f"note 1: {warning}"]
    assert result["frequency"]["covered"] == 1


def test_disable_regional_preferences(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(anki, "call", lambda action, **params: calls.append(params))
    workflows.process(
        "Practice",
        "es",
        tmp_path,
        notes=[note(1, "vídeo"), note(2, "video")],
        steps=STEPS,
        source_words=["video"],
        frequency_selection=Preferences(language_variants={}),
    )
    assert calls == [{"notes": [2], "tags": OVERFLOW}]


def test_preview_override_one_deck_skips_unrelated_decks(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    workflow = config.parse_workflow(
        {"decks": {"a": "First", "b": "Second"}, "flip_pairs": [["a", "b"]]}
    )
    Path("targets").write_text("one\ntwo")

    def stream(deck):
        assert deck == "Second"
        yield note(1, "one")
        yield note(2, "other")

    monkeypatch.setattr(anki, "iter_notes_in_deck", stream)
    args = cli.parser(workflow).parse_args(
        ["--minimize", "--deck", "b", "--compare-b", "targets", "--dry-run"]
    )
    assert cli.run(args, workflow=workflow) == 0
    assert "Selected 1/2 notes (exact)" in capsys.readouterr().out
    assert not Path("vocabulary").exists()


def test_selector_handles_one_pass_input_and_rejects_repeated_ids():
    notes = [Candidate(1, ("a",)), Candidate(2, ("b",))]
    assert select(iter(notes)).kept == {1, 2}
    with pytest.raises(ValueError, match="Duplicate note IDs"):
        select(notes + notes)


def test_workflow_export_keeps_original_written_forms(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(anki, "call", lambda action, **params: calls.append(params))
    workflows.process(
        "Practice",
        "plain",
        tmp_path,
        notes=[note(1, "cat"), note(2, "cat tail")],
        steps=[config.MINIMIZE, config.EXPORT_VOCABULARY],
        source_words=["cat"],
        export_code="test",
    )
    assert calls == [{"notes": [2], "tags": OVERFLOW}]
    assert (tmp_path / "test_words.txt").read_text() == "cat\ntail\n"
    assert (tmp_path / "test_missing.txt").read_text() == ""
    assert (tmp_path / "test_frequency.jsonl").is_file()


@pytest.mark.parametrize(
    "spelling", ["color", "COLORS", "honor", "honored", "traveling", "humor"]
)
def test_australian_spelling_keeps_other_targets_on_the_same_note(
    spelling, tmp_path, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        anki, "call", lambda action, **params: calls.append((action, params))
    )
    result = workflows.process(
        "Practice",
        "en",
        tmp_path,
        notes=[note(1, f"Set the {spelling}.")],
        steps=STEPS,
        source_words=["set", "colour", "honour", "travel", "humour"],
    )
    assert calls == [("addTags", {"notes": [1], "tags": REVIEW})]
    assert result["frequency"]["covered"] == result["frequency"]["selected"] == 1
    assert (tmp_path / "en_missing.txt").read_text().splitlines() == [
        "colour",
        "honour",
        "travel",
        "humour",
    ]
    row = json.loads((tmp_path / "en_frequency.jsonl").read_text().splitlines()[1])
    assert row["selected"] and row["matches"] == ["set"]


def test_both_spellings_on_one_front_preserve_the_valid_match(tmp_path):
    result = workflows.process(
        "Practice",
        "en",
        tmp_path,
        steps=STEPS,
        dry_run=True,
        notes=[note(1, "Set the color and the colour.")],
        source_words=["set", "colour"],
    )
    assert result["frequency"]["covered"] == 2
    assert result["missing"] == 0


def test_prefer_australian_spelling_when_coverage_ties(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        anki, "call", lambda action, **params: calls.append((action, params))
    )
    workflows.process(
        "Practice",
        "en",
        tmp_path,
        steps=STEPS,
        notes=[note(1, "Set the color."), note(2, "Set the colour.")],
        source_words=["set"],
    )
    assert calls == [("addTags", {"notes": [1], "tags": OVERFLOW})]


def test_shortfalls_count_each_word_independently(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        anki, "call", lambda action, **params: calls.append((action, params))
    )
    result = workflows.process(
        "Practice",
        "en",
        tmp_path,
        notes=[note(1, "Set the color."), note(2, "Set the colour.", OVERFLOW)],
        steps=STEPS,
        source_words=["set", "colour"],
        frequency_selection=Preferences(minimum_coverage=2),
    )
    assert calls == [
        ("removeTags", {"notes": [2], "tags": OVERFLOW}),
        ("addTags", {"notes": [1], "tags": REVIEW}),
    ]
    assert result["frequency"]["shortfalls"] == {"colour": 1}
    assert (tmp_path / "en_missing.txt").read_text() == ""


def test_strict_filter_is_scoped_to_minimization_with_en_au(tmp_path):
    kwargs = {
        "notes": [note(1, "Set the color.")],
        "source_words": ["set", "colour"],
        "dry_run": True,
    }
    for options in (
        {"steps": []},
        {"steps": STEPS, "frequency_selection": Preferences(language_variants={})},
    ):
        result = workflows.process("Practice", "en", tmp_path, **kwargs, **options)
        assert result["missing"] == 1


def test_australian_spelling_checks_whole_words_and_compounds(tmp_path):
    result = workflows.process(
        "Practice",
        "en",
        tmp_path,
        steps=STEPS,
        dry_run=True,
        notes=[
            note(1, "The color-coded map."),
            note(2, "The neighbor's map."),
            note(3, "The moment of glory."),
            note(4, "The colours of the flag."),
        ],
        source_words=["map", "moment", "colour"],
    )
    assert result["frequency"]["review"] == 1
    assert result["frequency"]["covered"] == 3


def test_australian_exclusions_apply_to_compound_targets(tmp_path):
    kwargs = {
        "notes": [note(1, "That map is color-coded")],
        "dry_run": True,
        "source_words": ["color-coded", "map"],
    }
    assert (
        workflows.process("Maps", "en", tmp_path, steps=STEPS, **kwargs)["missing"] == 1
    )
    assert workflows.process("Maps", "en", tmp_path, steps=[], **kwargs)["missing"] == 0
