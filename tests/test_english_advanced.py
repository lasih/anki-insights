"""Check advanced targets in context, independently of any existing cards."""

from pathlib import Path

from lemminflect import getAllLemmas

from anki_insights.config import word_list_paths
from anki_insights.frequency.plan import FrequencyPlan
from anki_insights.frequency.quality import Preferences
from anki_insights.languages.english import English

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data/english/sources/advanced_words.txt"


def test_default_english_list_is_the_complete_australian_vocabulary():
    path = word_list_paths(ROOT / "word-lists.json")["en"]
    assert path == SOURCE.with_name("australian_10000.txt")
    combined = path.read_text(encoding="utf-8")
    foundation = SOURCE.with_name("frequent_words.txt").read_text(encoding="utf-8")
    advanced = SOURCE.read_text(encoding="utf-8")
    expected = foundation.splitlines() + advanced.splitlines()
    assert combined.splitlines() == sorted(expected)
    assert len(set(expected)) == len(expected) == 10_000
    assert English().read_source(combined) == set(expected)


def _probe(word):
    # Synthetic test frames exercise part-of-speech tagging. Their surrounding
    # vocabulary is all foundation, so each probe should earn exactly one hit.
    roles = getAllLemmas(word)
    if "NOUN" in roles:
        return f"We talked about the {word}"
    if "VERB" in roles:
        return f"They might {word} again"
    if "ADJ" in roles:
        return f"It seems very {word}"
    if "ADV" in roles:
        return f"It happens {word}"
    return f"We talked about the {word}"


def test_each_advanced_target_can_be_credited_independently():
    english = English()
    words = SOURCE.read_text(encoding="utf-8").splitlines()
    plan = FrequencyPlan("en", english, words, Preferences())
    fronts = [_probe(word) for word in words]
    notes = [{"noteId": i, "tags": []} for i in range(1, len(words) + 1)]
    plan.collect(notes, fronts, english.words_many(fronts), set())
    for word, candidate in zip(words, plan.notes, strict=True):
        assert candidate.words == (word,)
    assert set(plan.finish()) == set(words)
    assert plan.summary["mandatory"] == len(words)
    assert not plan.review


def test_english_matches_in_context_without_false_credit():
    english = English()
    cases = {
        "Can I get a can of cola?": "cola",
        "My sister's a keen gamer": "gamer",
        "Their research was groundbreaking": "groundbreaking",
        "They distil their own gin here": "distil",
        "Have you enrolled in the course yet?": "enrol",
        "Those comments appalled me": "appal",
        "It instils a sense of confidence": "instil",
        "Can they fulfil the order by Friday?": "fulfil",
        "We've fulfilled our end of the deal": "fulfil",
        "They're fulfilling a promise": "fulfil",
        "Can we add some fresh chillies?": "chilli",
        "The team's finally gelled": "gel",
        "They've axed the project": "axe",
        "I'll meet you at the café": "cafe",
        "Where are my swimming goggles?": "goggles",
        "I broke my sunglasses": "sunglasses",
        "Could you pass the tongs?": "tongs",
        "She works in telecommunications": "telecommunications",
        "The foxes have built dens under the shed": "den",
        "Everyone said amen": "amen",
        "We waited with bated breath": "bate",
    }
    targets = set(cases.values()) | {"game", "colon", "chile", "jell", "ax"}
    plan = FrequencyPlan("en", english, targets, Preferences())
    for match in (english.comparison_matcher(targets), plan.match):
        for text, forms in zip(cases, match(cases), strict=True):
            assert forms & targets == {cases[text]}, text


def test_shared_verb_forms_respect_the_requested_spelling():
    english = English()
    plan = FrequencyPlan("en", english, {"fulfil", "order"}, Preferences())
    us = ["They fulfill orders", "He fulfills orders"]
    assert all(forms & plan.targets.keys() == {"order"} for forms in plan.match(us))
    assert plan.quality.spelling_warnings({"fulfills"})
    assert not plan.quality.spelling_warnings(
        {"fulfil", "fulfils", "fulfilled", "fulfilling", "enrolled", "distilled"}
    )
    match = english.comparison_matcher({"fulfill"})
    (forms,) = match(["They fulfilled the order"])
    assert "fulfill" in forms and "fulfil" not in forms


def test_spreadsheet_name_does_not_cover_the_verb_excel():
    english = English()
    targets = english.read_source("excel\nexport\ntable")
    assert targets == {"excel", "export", "table"}
    plan = FrequencyPlan("en", english, targets, Preferences())
    fronts = [
        "Can I export this table to Excel?",
        "She used to excel at tennis",
        "She really excels at maths",
    ]
    for match in (english.comparison_matcher(targets), plan.match):
        assert [forms & targets for forms in match(fronts)] == [
            {"export", "table"},
            {"excel"},
            {"excel"},
        ]


def test_advanced_selection_allows_foundation_vocabulary_and_plurals():
    english = English()
    targets = {"bedside", "ridge", "fort", "trout", "gamer", "capsicum"}
    plan = FrequencyPlan("en", english, targets, Preferences())
    fronts = [
        "I left the capsicum in the fridge",
        "There were forty gamers beside me at the tryout",
    ]
    notes = [{"noteId": 1, "tags": []}, {"noteId": 2, "tags": []}]
    plan.collect(notes, fronts, english.words_many(fronts), set())
    assert set(plan.finish()) == {"capsicum", "gamer"}
    assert not plan.review
