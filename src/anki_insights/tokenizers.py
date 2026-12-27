"""Word extraction for callers working with individual texts or batches."""

from .languages import profile


def words_many(texts, language, vocabulary=None):
    return profile(language).words_many(texts, vocabulary)


def words(text: str, language: str) -> set[str]:
    return next(words_many([text], language))
