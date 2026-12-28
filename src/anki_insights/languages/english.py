import unicodedata

from ..text import front_text
from .base import Language, spacy_model, written_words


def english_lemmas_many(texts, source=False):
    try:
        from lemminflect import getAllLemmas, getLemma
    except ImportError as exc:
        raise ValueError(
            "Install the project dependencies: pip install -e '.[en]'"
        ) from exc
    normalized = (text.replace("’", "'") for text in texts)
    for doc in spacy_model("en_core_web_sm").pipe(normalized, batch_size=128):
        lemmas = set()
        if "-" in doc.text:
            # spaCy splits compounds such as "break-up" into separate tokens.
            lemmas.update(word for word in written_words(doc.text) if "-" in word)
            if source and doc.text.strip().casefold() in lemmas:
                yield lemmas
                continue
        for token in doc:
            candidates = (
                getLemma(token.text, token.pos_, lemmatize_oov=False)
                if token.pos_ in {"NOUN", "VERB", "ADJ", "ADV"}
                else ()
            )
            if not candidates and token.pos_ in {"NOUN", "VERB", "ADJ", "ADV"}:
                known = getAllLemmas(token.text)
                if len(known) == 1:
                    candidates = next(iter(known.values()))
            if token.i + 1 < len(doc) and doc[token.i + 1].text in {"n't", "n’t"}:
                candidates = ()
            lemma = candidates[0] if candidates else token.lemma_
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

    def comparison_forms(self, fronts, written, targets):
        return {word for group in english_lemmas_many(fronts) for word in group}
