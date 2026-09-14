from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from typing import Any, Protocol, cast, runtime_checkable


class Tokenizer(Protocol):
    def tokenize(self, text: str) -> set[str]: ...


@runtime_checkable
class BatchTokenizer(Tokenizer, Protocol):
    """Optional ordered batch interface for tokenizers that benefit from it."""

    def tokenize_many(self, texts: Iterable[str]) -> Iterable[set[str]]: ...


class LanguageTokenizer(Tokenizer, Protocol):
    def count_words(self, text: str) -> int: ...


def has_word_character(text: str) -> bool:
    """Include the written Chinese zero, whose Unicode category is numeric."""
    return any(char.isalpha() or char == "〇" for char in text)


def _count_units(units: Iterable[str]) -> int:
    return sum(any(char.isalnum() for char in unit) for unit in units)


_SPACY_MODELS = {
    "en": "en_core_web_sm",
    "fr": "fr_core_news_sm",
    "es": "es_core_news_sm",
}
_ALIASES = {
    alias: code
    for code, aliases in {
        "en": "en english",
        "fr": "fr french",
        "es": "es spanish",
        "id": "id indonesian",
        "zh": "zh cn chinese mandarin",
        "ja": "ja jp japanese",
        "vi": "vi vietnamese",
    }.items()
    for alias in aliases.split()
}


def _language(language: str) -> str:
    try:
        return _ALIASES[language.lower().strip()]
    except KeyError:
        raise ValueError(f"Unsupported language: {language}") from None


def language_code(language: str) -> str:
    """Return the canonical code for a supported language or alias."""
    return _language(language)


def build_vocabulary_tokenizer(language: str) -> Tokenizer:
    """Keep surface forms and number words in spaCy vocabulary inventories.

    Using blank language rules makes matching independent of installed models
    and of the different grammatical contexts in sentences and word lists.
    Other languages use the project's existing segmenters and normalization.
    """
    code = _language(language)
    if code in {*_SPACY_MODELS, "id"}:
        return _VocabularySpacyTokenizer(code)
    return build_tokenizer(code)


def build_word_counter(language: str | None = None) -> Callable[[str], int]:
    """Load one segmenter per analysis; word counts do not need spaCy models."""
    if language is None:
        return lambda text: _count_units(text.split())
    code = _language(language)
    if code in {*_SPACY_MODELS, "id"}:
        import spacy

        nlp = spacy.blank(code)
        return lambda text: _count_units(
            token.text for token in nlp.make_doc(text or "")
        )
    return build_tokenizer(code).count_words


def build_tokenizer(language: str) -> LanguageTokenizer:
    """Create a tokenizer, loading dependencies only for the requested language."""
    code = _language(language)
    if code in _SPACY_MODELS:
        return SpacyTokenizer(_SPACY_MODELS[code])
    return {
        "id": IndonesianTokenizer,
        "zh": MandarinTokenizer,
        "ja": JapaneseTokenizer,
        "vi": VietnameseTokenizer,
    }[code]()


class SpacyTokenizer:
    def __init__(self, model_name: str) -> None:
        import spacy

        try:
            self._nlp = spacy.load(model_name)

        except OSError:
            language_code = next(
                (code for code, model in _SPACY_MODELS.items() if model == model_name),
                None,
            )

            if language_code is None:
                raise

            self._nlp = spacy.blank(language_code)

    def _normalize(self, token: Any) -> str:
        if token.is_space or token.is_punct or token.like_num:
            return ""

        return re.sub(
            r"^[^\w]+|[^\w]+$", "", (token.lemma_ or token.text).lower().strip()
        )

    def _tokens(self, doc: Iterable[Any]) -> set[str]:
        return {normalized for token in doc if (normalized := self._normalize(token))}

    def tokenize(self, text: str) -> set[str]:
        return self._tokens(self._nlp(text or ""))

    def tokenize_many(self, texts: Iterable[str]) -> Iterator[set[str]]:
        """Run spaCy's pipeline in batches, preserving input order."""
        return (self._tokens(doc) for doc in self._nlp.pipe(texts))

    def count_words(self, text: str) -> int:
        return _count_units(token.text for token in self._nlp.make_doc(text or ""))


class IndonesianTokenizer(SpacyTokenizer):
    def __init__(self) -> None:
        import spacy

        self._nlp = spacy.blank("id")


class _VocabularySpacyTokenizer(SpacyTokenizer):
    def __init__(self, language: str) -> None:
        import spacy

        self._nlp = spacy.blank(language)

    def _normalize(self, token: Any) -> str:
        if token.is_space or token.is_punct or token.like_url or token.like_email:
            return ""
        # Do not use like_num: it also excludes useful words such as "one".
        return token.text if any(c.isalpha() for c in token.text) else ""


class MandarinTokenizer:
    _chinese_re: re.Pattern[str] = re.compile(r"[\u4e00-\u9fff]")

    def __init__(
        self,
        use_opencc: bool = True,
        opencc_config: str = "t2s",
        char_fallback: bool = True,
    ) -> None:
        import jieba

        # Isolate dictionary changes made through jieba's process-global API.
        self._segment = jieba.Tokenizer().lcut
        # Retain the legacy argument; the old fallback never changed the result.

        self._converter: Any = None
        if use_opencc:
            try:
                from opencc import OpenCC
            except ImportError:
                pass
            else:
                self._converter = OpenCC(opencc_config)

    def _normalize_script(self, text: str) -> str:
        if self._converter is not None:
            return str(self._converter.convert(text))

        return text

    def _contains_chinese(self, text: str) -> bool:
        return bool(self._chinese_re.search(text)) or any(
            char == "〇"
            or unicodedata.name(char, "").startswith(
                ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
            )
            for char in text
        )

    def tokenize(self, text: str) -> set[str]:
        return {
            word.strip()
            for word in self._segment(self._normalize_script(text or ""), cut_all=False)
            if self._contains_chinese(word)
        }

    def count_words(self, text: str) -> int:
        return _count_units(
            self._segment(self._normalize_script(text or ""), cut_all=False)
        )


class JapaneseTokenizer:
    def __init__(self) -> None:
        try:
            from sudachipy import Dictionary, SplitMode
        except ImportError as exc:
            raise ImportError(
                "SudachiPy is required for Japanese tokenization. "
                "Install it with: pip install sudachipy sudachidict-core"
            ) from exc

        self._tokenizer = Dictionary().create()
        self._split_mode = SplitMode.C

    @staticmethod
    def _is_japanese(char: str) -> bool:
        code = ord(char)

        return (
            0x3040 <= code <= 0x309F  # Hiragana
            or 0x30A0 <= code <= 0x30FF  # Katakana
            or 0x4E00 <= code <= 0x9FFF  # Kanji
        )

    def _normalize(self, morpheme) -> str:
        surface = morpheme.surface().strip()

        if not surface:
            return ""

        if surface.isnumeric():
            return ""

        if all(not c.isalnum() and not self._is_japanese(c) for c in surface):
            return ""

        normalized = morpheme.dictionary_form()

        if normalized == "*":
            normalized = surface

        return normalized.lower()

    def tokenize(self, text: str) -> set[str]:
        return {
            normalized
            for morpheme in self._tokenizer.tokenize(
                text or "",
                self._split_mode,
            )
            if (normalized := self._normalize(morpheme))
        }

    def count_words(self, text: str) -> int:
        return _count_units(
            morpheme.surface()
            for morpheme in self._tokenizer.tokenize(text or "", self._split_mode)
        )


class VietnameseTokenizer:
    def __init__(self) -> None:
        from underthesea import word_tokenize

        self._segment = word_tokenize

    def _normalize(self, token: str) -> str:
        normalized = token.lower().strip()
        if normalized.isnumeric():
            return ""
        return re.sub(r"^[^\w]+|[^\w]+$", "", normalized)

    def _words(self, text: str) -> list[str]:
        return cast(str, self._segment(text or "", format="text")).split()

    def tokenize(self, text: str) -> set[str]:
        return {
            normalized
            for token in self._words(text)
            if (normalized := self._normalize(token))
        }

    def count_words(self, text: str) -> int:
        return _count_units(self._words(text))
