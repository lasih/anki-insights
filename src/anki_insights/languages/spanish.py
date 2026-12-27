import unicodedata

from .base import Language, lemma_lookup, spacy_model, written_words

# Only these spellings share a comparison entry. Accents otherwise matter.
_SPANISH_VARIANTS = (
    {"video", "vídeo"},
    {"chofer", "chófer"},
    {"periodo", "período"},
    {"futbol", "fútbol"},
    {"guion", "guión"},
    {"sexi", "sexy"},
    {"pícnic", "picnic"},
)


def spanish_comparison_forms(texts, written):
    forms = set(written)
    verbs = lemma_lookup("spanish_verbs.tsv.gz")
    for doc in spacy_model("es_core_news_sm").pipe(texts, batch_size=128):
        for token in doc:
            spelling = unicodedata.normalize("NFC", token.text).casefold()
            if spelling in verbs:
                forms.add(verbs[spelling])
                continue
            # The list distinguishes ella/él, me/yo, la/el and gracias/gracia.
            if token.pos_ == "PRON" or token.lower_ in {
                "la",
                "las",
                "los",
                "lo",
                "un",
                "una",
                "gracias",
            }:
                continue
            # Attached pronouns can produce extra lemmas, e.g. irme → ir yo.
            lemma = token.lemma_.partition(" ")[0]
            forms.update(written_words(lemma))
    for variants in _SPANISH_VARIANTS:
        if forms & variants:
            forms.update(variants)
    return forms


class Spanish(Language):
    name = "Spanish"
    comparison_modules = ("spacy", "es_core_news_sm")

    def comparison_forms(self, fronts, written, targets):
        return spanish_comparison_forms(fronts, written)
