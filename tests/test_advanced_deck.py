from types import SimpleNamespace

import pytest

from scripts import build_advanced_deck as deck


def setup_queue(folder, words):
    (folder / "queue.txt").write_text("\n".join(words))
    for n in range(1, deck.batch_count(words) + 1):
        deck.save_table(folder / f"batch-{n:02}.tsv", deck.FIELDS, [])

    def match(texts):
        return [set(text.lower().rstrip("?").split()) for text in texts]

    quality = SimpleNamespace(evaluate=lambda *args: ((), []))
    return set(words), match, quality, set(), set()


def draft(name, front, targets, kind="affirmative", meaning="ok"):
    back = f"¿{name}?" if kind == "question" else name
    return [
        name,
        front,
        back,
        targets,
        kind,
        "past-simple",
        "home",
        "ok",
        "ok",
        meaning,
        "reviewed",
    ]


def test_batches_and_early_coverage(tmp_path, monkeypatch):
    monkeypatch.setattr(deck, "SIZE", 2)
    data = setup_queue(tmp_path, ["one", "two", "three", "four", "five"])
    reports = tmp_path / "reports"
    deck.audit(tmp_path, data)
    assert [
        deck.read_words(path) for path in sorted(reports.glob("*-targets.txt"))
    ] == [["one", "two"], ["three", "four"], ["five"]]
    deck.save_table(
        tmp_path / "batch-01.tsv",
        deck.FIELDS,
        [
            draft("a", "One three four", "one three"),
            draft("b", "Two", "two", meaning=""),
            draft("c", "Four", "five"),
        ],
    )
    with pytest.raises(ValueError, match="Resolve"):
        deck.audit(tmp_path, data, publish=True)
    assert not (tmp_path / "advanced.tsv").exists()
    assert deck.read_words(reports / "batch-01-todo.txt") == ["two"]
    assert deck.read_words(reports / "batch-02-targets.txt") == ["four", "five"]
    assert deck.read_words(reports / "remaining.txt") == ["two", "four", "five"]


def sign(folder, number=1, **overrides):
    rows = []
    for row in deck.read_drafts(folder, number):
        if row["batch"] != number:
            continue
        row.update(editor="writer", reviewer="reader")
        row.update(dict.fromkeys(deck.CHECKS, "pass"))
        row.update(overrides)
        rows.append([row[k] for k in deck.REVIEW_FIELDS])
    deck.save_table(folder / f"review-{number:02}.tsv", deck.REVIEW_FIELDS, rows)


def small_fixture(monkeypatch):
    monkeypatch.setattr(deck, "GRAMMAR_MINIMUM", 1)
    monkeypatch.setattr("anki_insights.languages.english_practice.CORE", ())


def test_export_once(tmp_path, monkeypatch):
    small_fixture(monkeypatch)
    monkeypatch.setattr(deck, "GRAMMAR", ["past-simple"])
    data = setup_queue(tmp_path, ["one", "two", "three"])
    deck.save_table(
        tmp_path / "batch-01.tsv",
        deck.FIELDS,
        [
            draft("a", "One", "one"),
            draft("b", "Never two", "two", "negative"),
            draft("c", "Three?", "three", "question"),
        ],
    )
    sign(tmp_path)
    deck.audit(tmp_path, data, publish=True)
    lines = deck.read_words(tmp_path / "advanced.tsv")
    assert "#tags:advanced" in lines
    assert lines[6:] == ["One\ta", "Never two\tb", "Three?\t¿c?"]
    with pytest.raises(FileExistsError):
        deck.audit(tmp_path, data, publish=True)


def test_publish_incrementally(tmp_path, monkeypatch):
    monkeypatch.setattr(deck, "SIZE", 3)
    small_fixture(monkeypatch)
    monkeypatch.setattr(deck, "GRAMMAR", ["past-simple"])
    data = setup_queue(tmp_path, ["one", "two", "three", "four", "five", "six"])
    output = tmp_path / "imports"

    def publish(number):
        deck.audit(tmp_path, data, batch=number, destination=output)

    with pytest.raises(ValueError, match="Resolve"):
        publish(1)
    first = [
        draft("a", "One", "one"),
        draft("b", "Never two", "two", "negative"),
        draft("c", "Three?", "three", "question"),
    ]
    deck.save_table(tmp_path / "batch-01.tsv", deck.FIELDS, first)
    sign(tmp_path)
    publish(1)
    publish(1)
    combined = output / "advanced.tsv"
    original = combined.read_bytes()
    batches = output / "advanced-batches"
    assert original == (batches / "batch-01.tsv").read_bytes()
    deck.save_table(
        tmp_path / "batch-02.tsv",
        deck.FIELDS,
        [
            draft("d", "Four", "four"),
            draft("e", "Never five", "five", "negative"),
            draft("f", "Six?", "six", "question"),
        ],
    )
    sign(tmp_path, 2)
    publish(2)
    result = combined.read_bytes()
    assert result == original + b"".join(
        (batches / "batch-02.tsv").read_bytes().splitlines(True)[6:]
    )
    first[0][1] = "One again"
    deck.save_table(tmp_path / "batch-01.tsv", deck.FIELDS, first)
    sign(tmp_path)
    with pytest.raises(ValueError, match="has changed"):
        publish(2)
    assert combined.read_bytes() == result


def test_practice_expansions_require_real_examples():
    from anki_insights.languages.english_practice import practice_rows, sense_errors

    assert not sense_errors(
        "They’d have called if they’d known", "theyd-would theyd-had"
    )
    assert sense_errors("She'd never met him", "theyd-had")
    assert sense_errors("They went home", "theyd-would")
    assert sense_errors("She’d have left if she’d known", "shed-had")
    assert not sense_errors("We'd better hurry", "wed-better")
    assert sense_errors("We'd better hurry", "wed-had")
    assert sense_errors("Who'd you invite?", "")
    assert not sense_errors("Who'd you invite?", "whod-did")
    rows = [
        {
            "id": "1",
            "front": "They’d have called if they’d known",
            "grammar": "theyd-would theyd-had",
        },
        {"id": "2", "front": "We'd better hurry", "grammar": "wed-better"},
        {"id": "3", "front": "That's Sam's", "grammar": "possessive"},
    ]
    examples = {(f, m): ids for f, m, _, ids in practice_rows(rows)}
    assert examples["they'd", ""] == ["1"]
    assert examples["they'd", "had"] == examples["they'd", "would"] == ["1"]
    assert not examples["we'd", "had"] and not examples["she'd", ""]


def test_new_batch_cannot_borrow_old_contractions(tmp_path, monkeypatch):
    monkeypatch.setattr(deck, "SIZE", 3)
    small_fixture(monkeypatch)
    monkeypatch.setattr(deck, "GRAMMAR", ["past-simple"])
    data = setup_queue(tmp_path, ["one", "two", "three", "four", "five", "six"])
    monkeypatch.setattr("anki_insights.languages.english_practice.PRACTICE_MINIMUM", 1)
    monkeypatch.setattr("anki_insights.languages.english_practice.CORE", ("they'll",))
    for n, (a, b, c) in enumerate(
        [("one", "two", "three"), ("four", "five", "six")], 1
    ):
        deck.save_table(
            tmp_path / f"batch-{n:02}.tsv",
            deck.FIELDS,
            [
                draft(a, ("They'll " if n == 1 else "") + a, a),
                draft(b, "Never " + b, b, "negative"),
                draft(c, c + "?", c, "question"),
            ],
        )
        sign(tmp_path, n)
    output = tmp_path / "out"
    deck.audit(tmp_path, data, batch=1, destination=output)
    with pytest.raises(ValueError, match="Resolve"):
        deck.audit(tmp_path, data, batch=2, destination=output)
    assert "Batch 2: they'll" in (tmp_path / "reports/summary.json").read_text()


def test_published_batches_and_combined_import():
    from anki_insights.languages.english_practice import (
        CORE,
        PRACTICE_MINIMUM,
        contraction_tokens,
    )

    folder = deck.FOUNDATION.parent
    header = deck.import_file([])
    combined = header
    files = sorted((folder / "advanced-batches").glob("batch-*.tsv"))
    assert len(files) == 4
    for number, path in enumerate(files, 1):
        assert path.name == f"batch-{number:02}.tsv"
        data = path.read_bytes()
        assert data.startswith(header)
        combined += data[len(header) :]
        pairs = list(
            deck.csv.reader(deck.read_words(path)[6:], delimiter="\t", strict=True)
        )
        assert all(
            front and back and not front.startswith("#") for front, back in pairs
        )
        counts = deck.Counter(
            token for a, _ in pairs for token in set(contraction_tokens(a))
        )
        assert min(counts[f] for f in CORE) >= PRACTICE_MINIMUM
    assert (folder / "advanced.tsv").read_bytes() == combined


def test_published_australian_decks_cover_all_10000_targets():
    """Recompute coverage from the import fields without local review ledgers."""
    targets = set(deck.read_words(deck.MASTER))
    assert len(targets) == 10_000
    quality = deck.Quality("en", targets, deck.Preferences())
    match = deck.English().frequency_matcher(targets, quality.exclusions)
    fronts, backs = [], []
    for path in (deck.FOUNDATION, deck.FOUNDATION.with_name("advanced.tsv")):
        for front, back in deck.csv.reader(
            deck.read_words(path)[6:], delimiter="\t", strict=True
        ):
            assert front.endswith("?") == back.endswith("?") == ("¿" in back)
            assert not front.endswith(".") and not back.endswith(".")
            fronts.append(deck.front_text(front))
            backs.append(deck.html.unescape(back))
    assert len(set(map(deck.key, fronts))) == len(fronts)
    assert len(set(map(deck.key, backs))) == len(backs)
    covered = set().union(*match(fronts))
    assert not targets - covered


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "same_editor",
        "changed_front",
        "changed_back",
        "changed_grammar",
        "changed_type",
        "changed_targets",
        *deck.CHECKS,
    ],
)
def test_review_failure_blocks_both_exports(tmp_path, monkeypatch, failure):
    small_fixture(monkeypatch)
    monkeypatch.setattr(deck, "GRAMMAR", ["past-simple"])
    data = setup_queue(tmp_path, ["one"])
    deck.save_table(tmp_path / "batch-01.tsv", deck.FIELDS, [draft("a", "One", "one")])
    if failure == "same_editor":
        sign(tmp_path, reviewer=" WRITER ")
    elif failure.startswith("changed_"):
        sign(tmp_path, **{failure.removeprefix("changed_"): "old"})
    elif failure in deck.CHECKS:
        sign(tmp_path, **{failure: ""})
    for mode in ({"batch": 1}, {"publish": True}):
        with pytest.raises(ValueError, match="Resolve"):
            deck.audit(tmp_path, data, destination=tmp_path, **mode)
        assert (
            "unresolved linguistic reviews"
            in (tmp_path / "reports/summary.json").read_text()
        )
        assert len(deck.read_words(tmp_path / "reports/pending-01.tsv")) == 2
        assert not (tmp_path / "advanced.tsv").exists()
        assert not (tmp_path / "advanced-batches").exists()


def test_four_distinct_grammar_examples_per_batch(tmp_path, monkeypatch):
    monkeypatch.setattr(deck, "SIZE", 6)
    monkeypatch.setattr(deck, "GRAMMAR", ["past-simple"])
    monkeypatch.setattr("anki_insights.languages.english_practice.CORE", ())
    words = list("abcdefghijkl")
    data = setup_queue(tmp_path, words)
    for n in [1, 2]:
        drafts = []
        for i, word in enumerate(words[(n - 1) * 6 : n * 6]):
            kind = deck.KINDS[i % 3]
            front = ["", "Never ", ""][i % 3] + word + ("?" if i % 3 == 2 else "")
            row = draft(word, front, word, kind)
            if n == 2:
                row[5] = "past-simple past-simple" if i < 3 else "other"
            drafts.append(row)
        deck.save_table(tmp_path / f"batch-{n:02}.tsv", deck.FIELDS, drafts)
        sign(tmp_path, n)
    with pytest.raises(ValueError, match="Resolve"):
        deck.audit(tmp_path, data, publish=True)
    assert (
        "Batch 2: past-simple (3/4)" in (tmp_path / "reports/summary.json").read_text()
    )


def test_practice_floors_include_all_meanings_even_in_short_batches():
    from anki_insights.languages.english_practice import practice_rows

    checks = list(
        practice_rows([{"id": "a", "front": "She'd like it", "grammar": "shed-would"}])
    )
    assert len(checks) == 62 + 24
    assert {minimum for _, _, minimum, _ in checks} == {4}
