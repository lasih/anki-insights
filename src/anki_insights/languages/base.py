import gzip
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from importlib.util import find_spec

from ..text import front_text


def written_words(text: str) -> list[str]:
    """Keep combining marks attached to their letters across writing systems."""
    text = unicodedata.normalize("NFC", text).casefold()
    words = []
    start = None
    for i, char in enumerate(text):
        if char.isalpha():
            if start is None:
                start = i
        elif start is not None:
            # Many vowel signs have no precomposed form, even after NFC.
            if unicodedata.category(char).startswith("M"):
                continue
            if char in "-'’\u200c\u200d" and text[i + 1 : i + 2].isalpha():
                continue
            words.append(text[start:i])
            start = None
    if start is not None:
        words.append(text[start:])
    return words


@cache
def lemma_lookup(filename):
    resource = files("anki_insights").joinpath("data", filename)
    with (
        resource.open("rb") as compressed,
        gzip.open(compressed, "rt", encoding="utf-8") as source,
    ):
        return dict(line.rstrip("\n").split("\t") for line in source)


@cache
def spacy_model(name, token_match=None):
    try:
        import spacy

        nlp = spacy.load(name, disable=["parser", "ner"])
    except (ImportError, OSError) as exc:
        raise ValueError(
            f"Unable to load {name}. Install the matching language extra."
        ) from exc
    if token_match:
        nlp.tokenizer.token_match = re.compile(token_match, re.IGNORECASE).fullmatch
    return nlp


@dataclass(frozen=True)
class GeneratedField:
    name: str
    make_converter: Callable[[], Callable[[str], str]]


class Language:
    """Written-word defaults. Comparisons never feed back into duplicate tagging."""

    name = ""
    default_model = "Basic"
    generated_field: GeneratedField | None = None

    word_modules: tuple[str, ...] = ()
    comparison_modules: tuple[str, ...] = ()
    field_modules: tuple[str, ...] = ()

    def check_dependencies(self, code, *, compare, fields):
        modules = self.word_modules
        if compare:
            modules += self.comparison_modules
        if fields:
            modules += self.field_modules
        missing = [module for module in modules if find_spec(module) is None]
        if missing:
            raise ValueError(
                f"{self.name} requires {', '.join(missing)}. Install with python -m pip install -e '.[{code}]'"
            )

    def split(self, text):
        return written_words(text)

    def words_many(self, texts, vocabulary=None):
        for text in texts:
            yield set(self.split(text))

    def review_fronts(self, fronts: list[str]) -> list[str]:
        """Report possible data issues without changing which notes are processed."""
        return []

    def read_source(self, text):
        return list(dict.fromkeys(self.split(front_text(text))))

    def comparison_matcher(self, targets):
        """Return a batch function yielding one set of forms per front."""
        return self.words_many

    def frequency_matcher(self, targets, ignored_spellings):
        """Use ordinary comparisons unless a profile filters individual tokens."""
        return self.comparison_matcher(targets)

    def comparison_forms(self, fronts, written, targets):
        match = self.comparison_matcher(targets)
        if match == self.words_many:
            return written
        return {word for group in match(fronts) for word in group}
