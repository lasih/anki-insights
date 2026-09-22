"""Case-insensitive surface words, without linguistic normalization."""

import unicodedata
from collections.abc import Callable, Iterable, Iterator
from typing import Protocol, cast, runtime_checkable

from .languages import language_code


@runtime_checkable
class Tokenizer(Protocol):
    def tokenize(self, text: str) -> set[str]: ...


@runtime_checkable
class BatchTokenizer(Tokenizer, Protocol):
    def tokenize_many(self, texts: Iterable[str]) -> Iterable[set[str]]: ...


class LanguageTokenizer(Tokenizer, Protocol):
    def count_words(self, text: str) -> int: ...


def has_word_character(text: str) -> bool:
    return any(char.isalpha() or char == "〇" for char in text)


def _words(tokens: Iterable[str]) -> set[str]:
    return {token.lower() for token in tokens if has_word_character(token)}


def tokenize_many(tokenizer: Tokenizer, texts: Iterable[str]) -> Iterable[set[str]]:
    if isinstance(tokenizer, BatchTokenizer):
        return tokenizer.tokenize_many(texts)
    return (tokenizer.tokenize(text) for text in texts)


class IndonesianTokenizer:
    @staticmethod
    def _split(text: str) -> Iterator[str]:
        word: list[str] = []
        for index, char in enumerate(text):
            is_word = char.isalnum() or unicodedata.category(char).startswith("M")
            internal = (
                char in "-'’"
                and bool(word)
                and index + 1 < len(text)
                and text[index + 1].isalnum()
            )
            if is_word or internal:
                word.append(char)
            elif word:
                yield "".join(word)
                word.clear()
        if word:
            yield "".join(word)

    def tokenize(self, text: str) -> set[str]:
        return _words(self._split(text))

    def count_words(self, text: str) -> int:
        return sum(any(char.isalnum() for char in word) for word in self._split(text))


class SpacyTokenizer:
    """English token boundaries only; no trained pipeline or model download."""

    def __init__(self) -> None:
        import spacy
        from spacy.tokenizer import Tokenizer as SpacyWordTokenizer

        self._tokenizer = cast(SpacyWordTokenizer, spacy.blank("en").tokenizer)

    def tokenize(self, text: str) -> set[str]:
        return _words(token.text for token in self._tokenizer(text))

    def tokenize_many(self, texts: Iterable[str]) -> Iterator[set[str]]:
        for doc in self._tokenizer.pipe(texts):
            yield _words(token.text for token in doc)

    def count_words(self, text: str) -> int:
        return sum(
            any(char.isalnum() for char in token.text)
            for token in self._tokenizer(text)
        )


class MandarinTokenizer:
    """Jieba segmentation, preserving simplified and traditional characters."""

    def __init__(self) -> None:
        import jieba

        self._tokenizer = jieba.Tokenizer()

    def tokenize(self, text: str) -> set[str]:
        return _words(self.segment(text))

    def segment(self, text: str) -> list[str]:
        """Keep Jieba's ordered words for pronunciation and vocabulary consumers."""
        return self._tokenizer.lcut(text)

    def count_words(self, text: str) -> int:
        return sum(any(char.isalnum() for char in word) for word in self.segment(text))


def build_tokenizer(language: str) -> LanguageTokenizer:
    code = language_code(language)
    if code == "en":
        return SpacyTokenizer()
    if code == "id":
        return IndonesianTokenizer()
    return MandarinTokenizer()


def build_word_counter(language: str | None = None) -> Callable[[str], int]:
    if language is None:
        return lambda text: sum(
            any(char.isalnum() for char in word) for word in text.split()
        )
    return build_tokenizer(language).count_words
