import pytest
from typer.testing import CliRunner

from anki_insights import (
    INDONESIAN_IGNORED_WORDS,
    build_tokenizer,
    dedup_texts,
    no_frequency_found,
    run_frequency_flag,
)
from anki_insights.cli import app
from tests.helpers import DummyTokenizer, note


def test_independent_matches_and_front_only():
    notes = [
        note(1, "<b>APPLE</b> unusual"),
        note(2, "apple"),
        note(3, "pineapple", "apple"),
        note(4, ""),
    ]
    assert no_frequency_found(
        iter(notes), ["Apple"], DummyTokenizer(), language="en"
    ) == [3, 4]


def test_indonesian_ignores_and_overrides():
    notes = [
        note(1, "ke ya ini itu yang dan di untuk"),
        note(2, "dengan nasi"),
        note(3, "makan itu"),
        note(4, "saya"),
    ]
    frequent = [*INDONESIAN_IGNORED_WORDS, "makan", "saya"]
    assert no_frequency_found(
        notes, frequent, DummyTokenizer(), language="Indonesian"
    ) == [1, 2]
    assert no_frequency_found(
        notes, frequent, DummyTokenizer(), language="id", ignore_words=["MAKAN"]
    ) == [1, 2, 3]
    assert (
        no_frequency_found(
            notes, frequent, DummyTokenizer(), language="id", use_default_ignores=False
        )
        == []
    )
    assert (
        no_frequency_found([note(1, "di")], ["di"], DummyTokenizer(), language="en")
        == []
    )


def test_all_entries_ignored():
    assert no_frequency_found(
        [note(1, "di")], ["di"], DummyTokenizer(), language="id"
    ) == [1]


@pytest.mark.parametrize("batch", [False, True])
def test_shared_dedup_cleanup_and_tokenization(batch):
    class BatchDummy(DummyTokenizer):
        def tokenize_many(self, texts):
            return (self.tokenize(text) for text in texts)

    tokenizer = BatchDummy() if batch else DummyTokenizer()
    texts = ["<b>apple</b> pear", "apple&nbsp;pear", "", "unusual"] * 70
    rows = dedup_texts(texts, tokenizer).rows
    expected = [
        row["note_id"] for row in rows if "apple" not in row["tokens"].split(" | ")
    ]
    assert (
        no_frequency_found(
            (note(i, t) for i, t in enumerate(texts, 1)),
            ["apple"],
            tokenizer,
            language="en",
        )
        == expected
    )


@pytest.mark.parametrize("batch", [False, True])
def test_frequency_matching_preserves_visible_html_word_boundaries(batch):
    class BatchDummy(DummyTokenizer):
        def tokenize_many(self, texts):
            return (self.tokenize(text) for text in texts)

    tokenizer = BatchDummy() if batch else DummyTokenizer()
    assert no_frequency_found(
        [
            note(1, "apple<br>pear"),
            note(2, "<div>apple</div><div>pear</div>"),
            note(3, 'apple<img src="picture.jpg">pear'),
            note(4, "ap<b>ple</b> pear"),
            note(5, "<script>apple</script><style>apple</style>pear"),
            note(6, "[sound:apple]pear"),
        ],
        ["apple"],
        tokenizer,
        language="en",
    ) == [5, 6]


def test_frequency_matching_preserves_escaped_visible_text():
    assert no_frequency_found(
        [note(1, "&lt;apple&gt;"), note(2, "apple"), note(3, "")],
        ["&lt;apple&gt;"],
        DummyTokenizer(),
        language="en",
    ) == [2, 3]


def test_real_indonesian_tokenizer():
    pytest.importorskip("spacy")
    assert no_frequency_found(
        [note(1, "Ini, ya!"), note(2, "MAKAN nasi."), note(3, "pemakan")],
        ["ini", "ya", "makan"],
        build_tokenizer("id"),
        language="id",
    ) == [1, 3]


@pytest.mark.parametrize("dry_run", [True, False])
def test_runner_and_language_path(monkeypatch, tmp_path, client, dry_run):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "data/indonesian/vocabulary"
    folder.mkdir(parents=True)
    (folder / "id_frequent_words.txt").write_text("\ufeffdi\nmakan\n")
    monkeypatch.setattr(
        "anki_insights.frequency.build_tokenizer", lambda _: DummyTokenizer()
    )
    client.notes = [note(1, "di"), note(2, "makan"), note(3, "makan")]
    result = run_frequency_flag(
        "Indonesian::Sentences", "id", client=client, dry_run=dry_run
    )
    assert result.note_ids == [1]
    assert result.total == 3
    assert client.queries == ['deck:"Indonesian::Sentences"']
    assert client.tags == ([] if dry_run else [([1], "no_frequency_found")])
    assert client.removed_tags == client.created == []


def test_validation_before_tagging(monkeypatch, tmp_path, client):
    monkeypatch.setattr(
        "anki_insights.frequency.build_tokenizer", lambda _: DummyTokenizer()
    )
    with pytest.raises(FileNotFoundError):
        run_frequency_flag("test", "id", output_dir=tmp_path, client=client)
    path = tmp_path / "id_frequent_words.txt"
    path.write_text("")
    with pytest.raises(ValueError, match="empty"):
        run_frequency_flag("test", "id", output_dir=tmp_path, client=client)
    assert client.queries == []
    path.write_text("makan\n")
    client.notes = [note(1, "unusual"), {"noteId": 2, "fields": {}}]
    with pytest.raises(ValueError, match="no field"):
        run_frequency_flag("test", "id", output_dir=tmp_path, client=client)
    assert client.tags == []


def test_custom_field_and_empty_frequency():
    assert (
        no_frequency_found(
            [note(1, "apple", "pear")],
            ["pear"],
            DummyTokenizer(),
            "Back",
            language="en",
        )
        == []
    )
    with pytest.raises(ValueError, match="no usable tokens"):
        no_frequency_found([], [], DummyTokenizer(), language="en")


def test_cli(monkeypatch, tmp_path, client):
    monkeypatch.setattr(
        "anki_insights.frequency.build_tokenizer", lambda _: DummyTokenizer()
    )
    monkeypatch.setattr("anki_insights.frequency.AnkiClient", lambda _: client)
    (tmp_path / "id_frequent_words.txt").write_text("di\nmakan\n")
    client.notes = [note(1, "di"), note(2, "makan")]
    args = [
        "no-frequency-found",
        "--deck",
        "test",
        "--language",
        "id",
        "--output-dir",
        str(tmp_path),
    ]
    preview = CliRunner().invoke(app, [*args, "--dry-run"])
    assert preview.exit_code == 0, preview.output
    assert "matched=1 tag=no_frequency_found" in preview.output
    assert client.tags == []
    result = CliRunner().invoke(
        app, [*args, "--no-default-ignores", "--ignore-word", "makan"]
    )
    assert result.exit_code == 0, result.output
    assert client.tags == [([2], "no_frequency_found")]


def test_selection_preserves_inventory_coverage():
    from anki_insights import (
        collect_inventory,
        compare_inventories,
        select_frequency_sentences,
    )
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    frequent = collect_inventory(["jual", "makanan", "minum", "di"], normalizer)
    notes = [
        note(1, "menjual langka"),
        note(2, "dijual unik"),
        note(3, "makan"),
        note(4, "makanan"),
        note(5, "di"),
    ]
    result = select_frequency_sentences(notes, frequent, normalizer)
    assert result.keep_ids == [1, 4, 5]
    assert result.redundant_ids == [2, 3]
    assert result.rows[1]["status"] == "FREQUENCY_DUPLICATE"
    assert result.rows[2]["status"] == "NO_FREQUENCY_FOUND"
    assert result.covered_words == {"jual", "makanan", "di"}
    assert result.total_frequent_words == 4
    eligible = frequent
    before = compare_inventories(
        collect_inventory([n["fields"]["Front"]["value"] for n in notes], normalizer),
        eligible,
    )
    after = compare_inventories(
        collect_inventory(
            [
                n["fields"]["Front"]["value"]
                for n in notes
                if n["noteId"] in result.keep_ids
            ],
            normalizer,
        ),
        eligible,
    )
    assert before.covered_words == after.covered_words == len(result.covered_words)
    assert [r.status for r in before.matches] == [r.status for r in after.matches]


def test_selection_keeps_exact_matches_with_different_lemmas():
    from anki_insights import Inventory, Lexeme, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    frequent = Inventory(
        ["menjual"], [Lexeme("menjual", "other", "other")], normalizer.profile
    )
    result = select_frequency_sentences(
        [note(1, "menjual"), note(2, "menjual")], frequent, normalizer
    )
    assert result.keep_ids == [1]
    assert result.covered_words == {"menjual"}


def test_selection_handles_ambiguous_lemmas_without_counting_related_roots():
    from anki_insights import Inventory, Lexeme, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    class ContextualNormalizer(ExampleNormalizer):
        mapping = {
            "seen": Lexeme("seen", "see", "see"),
            "cut": Lexeme("cut", "saw", "saw"),
            "saw": Lexeme("saw", "other", "other"),
            "wooden": Lexeme("wooden", "wooden", "wood"),
        }

    normalizer = ContextualNormalizer()
    frequent = Inventory(
        ["saw", "saws", "sawed", "wood"],
        [
            Lexeme("saw", "see", "see"),
            Lexeme("saw", "saw", "saw"),
            Lexeme("saws", "saw", "saw"),
            Lexeme("sawed", "saw", "saw"),
            Lexeme("wood", "wood", "wood"),
        ],
        normalizer.profile,
    )
    result = select_frequency_sentences(
        [note(1, "seen"), note(2, "cut"), note(3, "saw"), note(4, "wooden")],
        frequent,
        normalizer,
    )
    assert result.keep_ids == [2]
    assert result.redundant_ids == [1, 3, 4]
    covered = {"saw", "saws", "sawed"}
    assert result.covered_words_before == result.covered_words == covered
    assert result.rows[1]["essential_frequent_words"] == "saw | sawed | saws"
    assert result.rows[2]["matched_frequent_words"] == "saw"
    assert result.rows[3]["status"] == "NO_FREQUENCY_FOUND"


def test_selection_snapshots_normalizer_evidence_between_sentences():
    from anki_insights import collect_inventory, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    class ReusingNormalizer(ExampleNormalizer):
        def analyze_many(self, texts):
            buffer = []
            for words in super().analyze_many(texts):
                buffer[:] = words
                yield buffer

    normalizer = ReusingNormalizer()
    frequent = collect_inventory(["apple", "pear"], normalizer)
    result = select_frequency_sentences(
        [note(1, "apple"), note(2, "pear")], frequent, normalizer
    )
    assert result.keep_ids == [1, 2]
    assert result.covered_words_before == result.covered_words == {"apple", "pear"}


@pytest.mark.parametrize("dry_run", [True, False])
def test_selection_runner_report_and_tags(monkeypatch, tmp_path, client, dry_run):
    from anki_insights import collect_inventory, run_frequency_selection
    from anki_insights.inventory import save_inventory
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    save_inventory(
        collect_inventory(["jual", "makanan"], normalizer),
        tmp_path / "id_frequent_words.txt",
    )
    monkeypatch.setattr(
        "anki_insights.frequency.LexicalNormalizer", lambda _: normalizer
    )
    client.notes = [note(1, "menjual"), note(2, "dijual"), note(3, "makanan")]
    report = tmp_path / "report.csv"
    result = run_frequency_selection(
        "test",
        "id",
        output_dir=tmp_path,
        report_path=report,
        client=client,
        dry_run=dry_run,
    )
    assert result.keep_ids == [1, 3]
    assert "FREQUENCY_DUPLICATE" in report.read_text()
    assert client.tags == ([] if dry_run else [([2], "frequency_duplicate")])
    assert client.removed_tags == (
        [] if dry_run else [([1, 2, 3], "frequency_duplicate")]
    )


def test_selection_cli(monkeypatch, tmp_path, client):
    from anki_insights import collect_inventory
    from anki_insights.inventory import save_inventory
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    save_inventory(
        collect_inventory(["jual"], normalizer), tmp_path / "id_frequent_words.txt"
    )
    monkeypatch.setattr(
        "anki_insights.frequency.LexicalNormalizer", lambda _: normalizer
    )
    monkeypatch.setattr("anki_insights.frequency.AnkiClient", lambda _: client)
    client.notes = [note(1, "menjual"), note(2, "dijual")]
    result = CliRunner().invoke(
        app,
        [
            "frequency-dedup",
            "--deck",
            "test",
            "--language",
            "id",
            "--output-dir",
            str(tmp_path),
            "--report-path",
            str(tmp_path / "report.csv"),
            "--dry-run",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "kept=1 matched=1" in result.output
    assert "covered_before=1 covered_after=1" in result.output
    assert client.tags == client.removed_tags == []


def test_selection_rejects_profile_mismatch():
    from anki_insights import Inventory, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    with pytest.raises(ValueError, match="profiles differ"):
        select_frequency_sentences(
            [], Inventory(["jual"], [], {"language": "id"}), ExampleNormalizer()
        )


def test_later_sentence_can_make_earlier_keeper_redundant():
    from anki_insights import collect_inventory, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    frequent = collect_inventory(["apple", "pear", "missing"], normalizer)
    notes = [
        note(1, "apple unusual"),
        note(2, "apple pear"),
        note(3, "pear rare"),
        note(4, "unlisted"),
    ]
    result = select_frequency_sentences(notes, frequent, normalizer)
    assert result.keep_ids == [2]
    assert result.redundant_ids == [1, 3, 4]
    assert result.covered_words_before == result.covered_words == {"apple", "pear"}
    assert result.rows[0]["status"] == "FREQUENCY_DUPLICATE"
    assert result.rows[0]["new_frequent_words"] == ""
    assert result.rows[1]["essential_frequent_words"] == "apple | pear"


def test_selection_properties_across_overlapping_decks():
    import random

    from anki_insights import (
        collect_inventory,
        compare_inventories,
        select_frequency_sentences,
    )
    from tests.helpers import ExampleNormalizer

    randomizer = random.Random(812)
    normalizer = ExampleNormalizer()
    frequent = collect_inventory(
        ["apple", "pear", "jual", "makanan", "di", "absent"], normalizer
    )
    entries = [
        "apple",
        "pear",
        "menjual",
        "dijual",
        "makanan",
        "makan",
        "di",
        "unlisted",
    ]
    for _ in range(50):
        notes = [
            note(i, " ".join(randomizer.sample(entries, randomizer.randrange(5))))
            for i in range(randomizer.randrange(1, 30))
        ]
        for ignores in [True, False]:
            result = select_frequency_sentences(
                notes, frequent, normalizer, use_default_ignores=ignores
            )
            kept = [n for n in notes if n["noteId"] in result.keep_ids]
            eligible = collect_inventory(frequent.words, normalizer)

            def covered(source):
                inventory = collect_inventory(
                    [n["fields"]["Front"]["value"] for n in source], normalizer
                )
                return {
                    r.word
                    for r in compare_inventories(inventory, eligible).matches
                    if r.status in {"exact", "lemma"}
                }

            assert (
                covered(notes)
                == covered(kept)
                == result.covered_words
                == result.covered_words_before
            )
            assert set(result.keep_ids).isdisjoint(result.redundant_ids)
            assert set(result.keep_ids) | set(result.redundant_ids) == {
                n["noteId"] for n in notes
            }
            # Every keeper matters to final coverage; removing any one loses a target.
            for n in kept:
                assert (
                    covered([other for other in kept if other != n])
                    < result.covered_words
                )
            rerun = select_frequency_sentences(
                kept, frequent, normalizer, use_default_ignores=ignores
            )
            assert rerun.keep_ids == result.keep_ids
            assert rerun.redundant_ids == []
            for row in result.rows:
                if row["status"] == "KEEP":
                    assert row["matched_frequent_words"]
                    assert row["new_frequent_words"]
                    assert row["essential_frequent_words"]
                else:
                    assert (
                        row["essential_frequent_words"]
                        == row["new_frequent_words"]
                        == ""
                    )


def test_selection_empty_deck_and_custom_field_ignores():
    from anki_insights import collect_inventory, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    frequent = collect_inventory(["apple", "pear"], normalizer)
    empty = select_frequency_sentences([], frequent, normalizer)
    assert empty.covered_words == empty.covered_words_before == set()
    assert empty.keep_ids == empty.redundant_ids == []
    result = select_frequency_sentences(
        [note(1, "apple", "pear"), note(2, "pear", "apple")],
        frequent,
        normalizer,
        front_field="Back",
        ignore_words=["APPLE"],
    )
    assert result.keep_ids == [1, 2]
    assert result.redundant_ids == []


def test_selection_failure_does_not_change_tags(monkeypatch, tmp_path, client):
    from anki_insights import collect_inventory, run_frequency_selection
    from anki_insights.inventory import save_inventory
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    save_inventory(
        collect_inventory(["apple"], normalizer), tmp_path / "id_frequent_words.txt"
    )
    monkeypatch.setattr(
        "anki_insights.frequency.LexicalNormalizer", lambda _: normalizer
    )
    client.notes = [note(1, "apple"), {"noteId": 2, "fields": {}}]
    with pytest.raises(ValueError, match="no field"):
        run_frequency_selection(
            "test",
            "id",
            output_dir=tmp_path,
            report_path=tmp_path / "report.csv",
            client=client,
        )
    assert client.tags == client.removed_tags == []
    assert not (tmp_path / "report.csv").exists()


def test_ignored_word_only_example_is_preserved():
    from anki_insights import collect_inventory, select_frequency_sentences
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    frequent = collect_inventory(["apple", "kok", "missing"], normalizer)
    result = select_frequency_sentences(
        [note(1, "apple"), note(2, "kok"), note(3, "kok"), note(4, "unlisted")],
        frequent,
        normalizer,
    )
    assert result.keep_ids == [1, 2]
    assert result.redundant_ids == [3, 4]
    assert result.covered_words_before == result.covered_words == {"apple", "kok"}
    assert result.total_frequent_words == 3
    assert result.rows[1]["essential_frequent_words"] == "kok"


@pytest.mark.parametrize("same_count", [False, True])
def test_independent_regression_check_blocks_all_writes(
    monkeypatch, tmp_path, client, same_count
):
    from dataclasses import replace

    from anki_insights import (
        collect_inventory,
        compare_inventories,
        run_frequency_selection,
    )
    from anki_insights.inventory import LexicalCoverage, save_inventory
    from tests.helpers import ExampleNormalizer

    normalizer = ExampleNormalizer()
    save_inventory(
        collect_inventory(["apple", "pear"], normalizer),
        tmp_path / "id_frequent_words.txt",
    )
    monkeypatch.setattr(
        "anki_insights.frequency.LexicalNormalizer", lambda _: normalizer
    )
    calls = 0

    def corrupt_after(deck, frequent):
        nonlocal calls
        calls += 1
        actual = compare_inventories(deck, frequent)
        if calls == 2:
            # Simulate a selector regression: lose apple, optionally gain pear.
            # Equal counts must not hide a change in which entries are covered.
            return LexicalCoverage(
                [
                    replace(
                        row,
                        status="exact"
                        if same_count and row.word == "pear"
                        else "missing",
                    )
                    for row in actual.matches
                ],
                [],
            )
        return actual

    monkeypatch.setattr("anki_insights.frequency.compare_inventories", corrupt_after)
    client.notes = [note(1, "apple"), note(2, "apple")]
    report = tmp_path / "report.csv"
    report.write_text("previous report\n")
    with pytest.raises(ValueError, match="Lost entries: apple"):
        run_frequency_selection(
            "test", "id", output_dir=tmp_path, report_path=report, client=client
        )
    assert calls == 2
    assert client.tags == client.removed_tags == []
    assert report.read_text() == "previous report\n"
