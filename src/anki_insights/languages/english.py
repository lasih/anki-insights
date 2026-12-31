import unicodedata
from functools import cache, lru_cache, partial

from ..text import front_text
from .base import Language, spacy_model, written_words

# These forms are frequently misanalysed in ordinary sentences, e.g. a
# computer gamer becomes a comparative of "game" and cola becomes "colon".
_HEADWORDS = {
    "alas",
    "amen",
    "chilli",
    "cola",
    "crew",
    "gamer",
    "gel",
    "graffiti",
    "groundbreaking",
    "oops",
    "sunglasses",
    "tongs",
}
_FORMS = {
    "bated": "bate",
    "chillies": "chilli",
    "dens": "den",
    "gelled": "gel",
    "gelling": "gel",
    "gels": "gel",
}

# Australian and US base forms differ, but the past tense and -ing forms
# coincide. Resolve shared forms against the requested list, once per batch.
SINGLE_L_VERBS = ("appal", "distil", "enrol", "fulfil", "instil")


@cache
def english_spelling_words():
    """Supplement lemminflect with known words such as fridge and beside."""
    model = spacy_model("en_core_web_sm")
    lookups = model.get_pipe("lemmatizer").lookups
    index = lookups.get_table("lemma_index", {})
    return frozenset(model.Defaults.stop_words).union(*index.values())


def _preferred_forms(targets):
    forms = {word: word for word in _HEADWORDS}
    forms.update(_FORMS)
    for base in SINGLE_L_VERBS:
        forms[base] = forms[base + "s"] = base
        if base in targets:
            forms[base + "led"] = forms[base + "ling"] = base
    if "axe" in targets:
        forms["axed"] = forms["axing"] = "axe"
    if "cafe" in targets and "café" not in targets:
        forms["café"] = forms["cafés"] = "cafe"
    return forms


@lru_cache(maxsize=32768)
def _dictionary_lemma(word, pos):
    from lemminflect import getAllLemmas, getLemma

    candidates = getLemma(word, pos, lemmatize_oov=False)
    if not candidates:
        known = getAllLemmas(word)
        if len(known) == 1:
            candidates = next(iter(known.values()))
    return candidates[0] if candidates else None


def english_lemmas_many(texts, source=False, *, ignored_spellings=(), targets=()):
    try:
        from lemminflect import getAllLemmas
    except ImportError as exc:
        raise ValueError(
            "Install the project dependencies: pip install -e '.[en]'"
        ) from exc
    preferred = _preferred_forms(targets)
    normalized = (text.replace("’", "'") for text in texts)
    for doc in spacy_model("en_core_web_sm").pipe(normalized, batch_size=128):
        lemmas = set()
        if "-" in doc.text:
            # spaCy splits compounds such as "break-up" into separate tokens.
            lemmas.update(
                word
                for word in written_words(doc.text)
                if "-" in word
                and not any(part in ignored_spellings for part in word.split("-"))
            )
            if source and doc.text.strip().casefold() in lemmas:
                yield lemmas
                continue
        for token in doc:
            # Keep the full sentence for context. Skip only the US spelling
            # before lemmatisation can merge forms like traveled and travelled.
            if token.lower_ in ignored_spellings:
                continue
            # The spreadsheet application does not demonstrate the verb.
            if len(doc) > 1 and token.text == "Excel" and token.pos_ == "PROPN":
                continue
            if token.lower_ in preferred:
                lemmas.add(preferred[token.lower_])
                continue
            contracted = token.i + 1 < len(doc) and doc[token.i + 1].text in {
                "n't",
                "n’t",
            }
            lemma = token.lemma_
            if not contracted and token.pos_ in {"NOUN", "VERB", "ADJ", "ADV"}:
                lemma = _dictionary_lemma(token.text, token.pos_) or lemma
            lemma = unicodedata.normalize("NFC", lemma).casefold()
            if len(doc) == 1 and token.pos_ == "VERB":
                word = unicodedata.normalize("NFC", token.text).casefold()
                if word.isalpha() and word in getAllLemmas(word).get("NOUN", ()):
                    # A standalone "saw" may be the noun or a form of see.
                    lemmas.add(word)
                    if source:
                        continue
            if lemma == "people" and token.pos_ == "NOUN":
                lemma = "person"
            if lemma.isalpha():
                lemmas.add(lemma)
        yield lemmas


class English(Language):
    name = "English"
    comparison_modules = ("spacy", "en_core_web_sm", "lemminflect")

    def read_source(self, text):
        lines = map(front_text, text.splitlines())
        return {
            word for group in english_lemmas_many(lines, source=True) for word in group
        }

    def comparison_matcher(self, targets):
        return partial(english_lemmas_many, targets=targets)

    def frequency_matcher(self, targets, ignored_spellings):
        return partial(
            english_lemmas_many, targets=targets, ignored_spellings=ignored_spellings
        )
