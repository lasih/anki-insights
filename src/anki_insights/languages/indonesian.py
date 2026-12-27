from ..text import front_text
from .base import Language, lemma_lookup, written_words


def indonesian_lemmas_many(texts):
    lemmas = lemma_lookup("indonesian_lemmas.tsv.gz")
    for text in texts:
        yield {lemmas.get(word, word) for word in written_words(text)}


class Indonesian(Language):
    name = "Indonesian"

    def read_source(self, text):
        lines = map(front_text, text.splitlines())
        words = (
            word for group in indonesian_lemmas_many(lines) for word in sorted(group)
        )
        return list(dict.fromkeys(words))

    def comparison_forms(self, fronts, written, targets):
        return {word for group in indonesian_lemmas_many(fronts) for word in group}
