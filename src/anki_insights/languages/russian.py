import re
import unicodedata
from functools import lru_cache

from .base import Language, spacy_model, written_words


def russian_text(text):
    """Remove optional learner stress marks without losing й or ё."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"(?<=[а-яёА-ЯЁ])\u0301", "", text)
    return text.replace("‐", "-").replace("‑", "-")


@lru_cache(maxsize=1)
def _russian_dictionary():
    import pymorphy3

    return pymorphy3.MorphAnalyzer(lang="ru")


@lru_cache(maxsize=32768)
def _russian_base(word):
    # spaCy sometimes leaves an inflection unchanged (e.g. мне or шёл).
    # Skip guesses for unknown words and preserve ambiguous headwords.
    parses = [p for p in _russian_dictionary().parse(word) if p.is_known]
    if not parses or any(p.normal_form == word for p in parses):
        return word
    return parses[0].normal_form


def russian_forms_many(texts):
    # Keep кто-то and по-русски together, as in the written-word export.
    nlp = spacy_model("ru_core_news_sm", token_match=r"[а-яё]+(?:-[а-яё]+)+")
    for doc in nlp.pipe(map(russian_text, texts), batch_size=128):
        forms = set(written_words(doc.text))
        for token in doc:
            word = token.text.casefold()
            if not re.fullmatch(r"[а-яё]+(?:-[а-яё]+)*", word):
                continue
            lemma = token.lemma_.casefold()
            # Keep both readings of ее, but don't collapse все and всё.
            if word == "ее":
                forms.add("её")
            if word == "все" and lemma in {"все", "всё"}:
                continue
            if lemma == word:
                lemma = _russian_base(word)
            if word in {"занят", "занята", "занято", "заняты"}:
                forms.add("занятый")
            # OpenCorpora uses the historical singular for modern деньги.
            forms.add("деньги" if lemma == "деньга" else lemma)
        yield forms


def russian_comparison_forms(texts, written):
    return set(written) | {
        word for group in russian_forms_many(texts) for word in group
    }


class Russian(Language):
    name = "Russian"
    comparison_modules = ("spacy", "ru_core_news_sm", "pymorphy3", "pymorphy3_dicts_ru")

    def split(self, text):
        return written_words(russian_text(text))

    def review_fronts(self, fronts):
        flagged = 0
        for text in fronts:
            letters = [c for c in text if c.isalpha()]
            if letters and not any(
                unicodedata.name(c, "").startswith("CYRILLIC ") for c in letters
            ):
                flagged += 1
        if not flagged:
            return []
        message = (
            f"{flagged} of {len(fronts)} fronts contain letters but no Cyrillic. "
            "Check the deck assignment. These notes are included in the results."
        )
        return [message]

    def comparison_matcher(self, targets):
        return russian_forms_many
