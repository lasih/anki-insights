import json
from dataclasses import replace

import pytest

from anki_insights.inventory import (
    Inventory,
    analysis_path,
    collect_inventory,
    compare_inventories,
    load_inventory,
    save_inventory,
)
from anki_insights.normalization import NORMALIZATION_STRATEGY, Lexeme
from tests.helpers import ExampleNormalizer


def test_exact_lemma_related_and_missing_are_distinct():
    normalizer = ExampleNormalizer()
    deck = collect_inventory(["menjual makanan belajar"], normalizer)
    frequent = collect_inventory(
        ["menjual", "jual", "makan", "pelajaran", "sepatu"], normalizer
    )
    result = compare_inventories(deck, frequent)
    assert [row.status for row in result.matches] == [
        "exact",
        "lemma",
        "related",
        "related",
        "missing",
    ]
    assert result.matches[1].matched_forms == "menjual"
    assert result.covered_words == 2
    assert result.coverage_percent == 40
    assert result.related_words == ["makan", "pelajaran"]
    assert result.missing_words == ["makan", "pelajaran", "sepatu"]
    assert result.missing_lemmas == ["makan", "pelajaran", "sepatu"]
    assert compare_inventories(deck, frequent, limit=2).coverage_percent == 100


def test_missing_lemma_targets_are_compact_and_keep_frequency_priority():
    normalizer = ExampleNormalizer()
    deck = collect_inventory(["makanan"], normalizer)
    frequent = collect_inventory(["dijual", "makan", "menjual", "jual"], normalizer)
    result = compare_inventories(deck, frequent)
    assert result.missing_words == ["dijual", "makan", "menjual", "jual"]
    assert result.missing_lemmas == ["jual", "makan"]
    assert result.related_words == ["makan"]


def test_inventory_retains_multiple_contexts_for_one_surface():
    inventory = Inventory(
        ["saw"],
        [Lexeme("saw", "see", "see"), Lexeme("saw", "saw", "saw")],
        {"language": "en"},
    )
    frequent = Inventory(
        ["see", "saw"],
        [Lexeme("see", "see", "see"), Lexeme("saw", "saw", "saw")],
        inventory.profile,
    )
    assert [row.status for row in compare_inventories(inventory, frequent).matches] == [
        "lemma",
        "exact",
    ]


def test_inventory_round_trip_and_no_nlp_during_comparison(tmp_path):
    inventory = collect_inventory(["menjual makanan"], ExampleNormalizer())
    path = tmp_path / "id_deck_words.txt"
    save_inventory(inventory, path, sort_words=True)
    loaded = load_inventory(path, "id")
    assert loaded.lexemes == inventory.lexemes
    assert loaded.words == sorted(inventory.words)
    assert compare_inventories(loaded, loaded).coverage_percent == 100


def test_changed_words_invalidate_evidence(tmp_path):
    path = tmp_path / "id_deck_words.txt"
    save_inventory(collect_inventory(["menjual"], ExampleNormalizer()), path)
    path.write_text("other\n")
    with pytest.raises(ValueError, match="Stale lemma analysis"):
        load_inventory(path, "id")


def test_profile_mismatch_is_rejected():
    inventory = collect_inventory(["menjual"], ExampleNormalizer())
    changed = replace(inventory, profile={**inventory.profile, "version": "other"})
    with pytest.raises(ValueError, match="profiles differ"):
        compare_inventories(inventory, changed)


def test_missing_analysis_explains_how_to_regenerate(tmp_path):
    with pytest.raises(ValueError, match="--normalization lemma"):
        load_inventory(tmp_path / "id_deck_words.txt", "id")


def test_invalid_or_incomplete_evidence_is_rejected(tmp_path):
    path = tmp_path / "id_deck_words.txt"
    save_inventory(collect_inventory(["menjual"], ExampleNormalizer()), path)
    evidence = json.loads(analysis_path(path).read_text())
    evidence["lexemes"] = []
    analysis_path(path).write_text(json.dumps(evidence))
    with pytest.raises(ValueError, match="Incomplete normalization evidence"):
        load_inventory(path, "id")


def test_failed_evidence_write_does_not_reuse_old_lemmas_for_same_words(
    tmp_path, monkeypatch
):
    path = tmp_path / "id_deck_words.txt"
    inventory = collect_inventory(["menjual"], ExampleNormalizer())
    save_inventory(inventory, path)

    def fail(*args, **kwargs):
        raise OSError("write failed")

    monkeypatch.setattr("anki_insights.inventory.json.dump", fail)
    with pytest.raises(OSError, match="write failed"):
        save_inventory(
            replace(inventory, lexemes=[Lexeme("menjual", "other", "other")]), path
        )
    with pytest.raises(ValueError, match="Missing lemma analysis"):
        load_inventory(path, "id")


@pytest.mark.parametrize("word", ["", " word", "two\nwords", "two\rwords"])
def test_invalid_words_preserve_previous_inventory_and_evidence(tmp_path, word):
    path = tmp_path / "id_deck_words.txt"
    original = collect_inventory(["menjual"], ExampleNormalizer())
    save_inventory(original, path)
    contents = path.read_bytes(), analysis_path(path).read_bytes()
    invalid = replace(original, words=[word], lexemes=[Lexeme(word, word, word)])
    with pytest.raises(ValueError, match="non-empty and occupy one line"):
        save_inventory(invalid, path)
    assert (path.read_bytes(), analysis_path(path).read_bytes()) == contents
    assert load_inventory(path, "id").lexemes == original.lexemes


def test_limited_collection_does_not_read_beyond_required_entries():
    def texts():
        yield "menjual"
        raise AssertionError("read too far")

    result = collect_inventory(texts(), ExampleNormalizer(), limit=1)
    assert result.words == ["menjual"]


def test_collected_profile_is_an_independent_snapshot():
    normalizer = ExampleNormalizer()
    normalizer.profile = {"language": "id", "strategy": "original"}
    inventory = collect_inventory(["menjual"], normalizer)
    normalizer.profile["strategy"] = "changed"
    assert inventory.profile["strategy"] == "original"


@pytest.mark.parametrize("strategy", ["conservative-lemma-v1", "conservative-lemma-v3"])
def test_outdated_builtin_evidence_requires_regeneration_even_when_files_match(
    tmp_path, strategy
):
    inventory = collect_inventory(["menjual"], ExampleNormalizer())
    inventory = replace(inventory, profile={"language": "id", "strategy": strategy})
    path = tmp_path / "id_deck_words.txt"
    save_inventory(inventory, path)
    with pytest.raises(ValueError, match="regenerate both inventories"):
        load_inventory(path, "id")
    save_inventory(
        replace(
            inventory, profile={**inventory.profile, "strategy": NORMALIZATION_STRATEGY}
        ),
        path,
    )
    assert load_inventory(path, "id").lexemes == inventory.lexemes
