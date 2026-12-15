import gzip
import re
import unicodedata
from functools import lru_cache
from importlib.resources import files

import jieba

jieba.setLogLevel("ERROR")


class MandarinTokenizer:
    def __init__(self, vocabulary=None):
        self._tokenizer = jieba
        if vocabulary is not None:
            self._tokenizer = jieba.Tokenizer()
            for word in sorted(vocabulary):
                self._tokenizer.add_word(word)

    def segment(self, text: str) -> list[str]:
        return self._tokenizer.lcut(text)


def _written_words(text: str) -> set[str]:
    text = unicodedata.normalize("NFC", text).casefold()
    return set(re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", text, re.UNICODE))


@lru_cache(maxsize=1)
def _indonesian_lemmas():
    resource = files("anki_insights").joinpath("data/indonesian_lemmas.tsv.gz")
    with (
        resource.open("rb") as compressed,
        gzip.open(compressed, "rt", encoding="utf-8") as source,
    ):
        return dict(line.rstrip("\n").split("\t") for line in source)


def indonesian_lemmas_many(texts):
    lemmas = _indonesian_lemmas()
    for text in texts:
        yield {lemmas.get(word, word) for word in _written_words(text)}


@lru_cache(maxsize=1)
def _english():
    try:
        import spacy

        return spacy.load("en_core_web_sm", disable=["parser", "ner"])
    except (ImportError, OSError) as exc:
        raise ValueError("Install the project dependencies: pip install -e .") from exc


def english_lemmas_many(texts, source=False):
    try:
        from lemminflect import getAllLemmas, getLemma
    except ImportError as exc:
        raise ValueError("Install the project dependencies: pip install -e .") from exc
    for doc in _english().pipe(texts, batch_size=128):
        lemmas = set()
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
            if source and len(doc) == 1 and token.pos_ == "VERB":
                word = unicodedata.normalize("NFC", token.text).casefold()
                if word in getAllLemmas(word).get("NOUN", ()):
                    lemma = word
            if lemma == "people" and token.pos_ == "NOUN":
                lemma = "person"
            if lemma.isalpha():
                lemmas.add(lemma)
        yield lemmas


def words_many(texts, language, vocabulary=None):
    if language == "zh":
        tokenizer = MandarinTokenizer(vocabulary)
        for text in texts:
            text = unicodedata.normalize("NFC", text).casefold()
            yield {
                part.strip()
                for part in tokenizer.segment(text)
                if any(c.isalpha() for c in part)
            }
    else:
        for text in texts:
            yield _written_words(text)


def words(text: str, language: str) -> set[str]:
    return next(words_many([text], language))
