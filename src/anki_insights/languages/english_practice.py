"""Practice targets for the Australian English sentence deck."""

from collections import Counter
from itertools import pairwise

from .base import written_words

CONTRACTIONS = [
    "I'm",
    "you're",
    "he's",
    "she's",
    "it's",
    "we're",
    "they're",
    "who's",
    "that's",
    "there's",
    "I've",
    "you've",
    "we've",
    "they've",
    "I'll",
    "you'll",
    "he'll",
    "she'll",
    "it'll",
    "we'll",
    "they'll",
    "that'll",
    "I'd",
    "you'd",
    "he'd",
    "she'd",
    "it'd",
    "we'd",
    "they'd",
    "don't",
    "doesn't",
    "didn't",
    "isn't",
    "aren't",
    "wasn't",
    "weren't",
    "haven't",
    "hasn't",
    "hadn't",
    "can't",
    "couldn't",
    "won't",
    "wouldn't",
    "shouldn't",
    "mustn't",
    "needn't",
    "could've",
    "would've",
    "should've",
    "might've",
    "must've",
    "let's",
    "there'll",
    "that'd",
    "what's",
    "why's",
    "where's",
    "when's",
    "how's",
    "who'll",
    "who'd",
    "how'd",
]
CORE = tuple(form.casefold() for form in CONTRACTIONS)
SENSES = {
    **{f"{p}'d": ("had", "would") for p in ("i", "you", "he", "she", "it", "they")},
    "we'd": ("had", "would", "better"),
    "who'd": ("did", "had", "would"),
    **{f"{p}'s": ("is", "has") for p in ("he", "she", "it")},
}


PRACTICE_MINIMUM = 4


def sense_tag(form, meaning):
    return form.replace("'", "") + "-" + meaning


def contraction_tokens(front):
    return written_words(front.replace("’", "'"))


def sense_errors(front, grammar):
    """Require the reviewer to expand each ambiguous pronoun contraction."""
    words = contraction_tokens(front)
    counts = Counter(words)
    tags = grammar.split()
    better = Counter(a for a, b in pairwise(words) if b == "better")
    errors = []
    for form, meanings in SENSES.items():
        labels = {sense_tag(form, m) for m in meanings}
        if form.endswith("'d") and form != "who'd":
            tag = sense_tag(form, "better")
            labels.add(tag)
            if tags.count(tag) != better[form]:
                errors.append(f"check {form} better")
        if counts[form] != sum(t in labels for t in tags):
            errors.append(f"check expansion of {form}")
    return errors


def practice_rows(rows):
    """Count once per retained ID, even when both senses occur on one card."""
    minimum = PRACTICE_MINIMUM
    tokens = [
        (r["id"], set(contraction_tokens(r["front"])), set(r["grammar"].split()))
        for r in rows
    ]
    for form in CORE:
        yield form, "", minimum, [i for i, words, _ in tokens if form in words]
        for meaning in SENSES.get(form, ()):
            label = sense_tag(form, meaning)
            yield (
                form,
                meaning,
                minimum,
                [i for i, words, labels in tokens if form in words and label in labels],
            )
