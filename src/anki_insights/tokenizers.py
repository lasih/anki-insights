from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any, Protocol, cast


class Tokenizer(Protocol):
    def tokenize(self, text: str) -> set[str]: ...


class LanguageTokenizer(Tokenizer, Protocol):
    def count_words(self, text: str) -> int: ...


def _count_units(units: Iterable[str]) -> int:
    return sum(any(char.isalnum() for char in unit) for unit in units)


def build_word_counter(language: str | None = None) -> Callable[[str], int]:
    """Load one segmenter per analysis; retain repetitions and numeric words."""
    if language is None:
        return lambda text: _count_units(text.split())
    return build_tokenizer(language).count_words


def build_tokenizer(language: str) -> LanguageTokenizer:
    """Create a tokenizer, loading dependencies only for the requested language."""
    normalized: str = language.lower().strip()

    if normalized in {"zh", "cn", "chinese", "mandarin"}:
        return MandarinTokenizer()

    if normalized in {"vi", "vietnamese"}:
        return VietnameseTokenizer()

    if normalized in {"id", "indonesian"}:
        return IndonesianTokenizer()

    if normalized in {"fr", "french"}:
        return SpacyTokenizer("fr_core_news_sm")

    if normalized in {"es", "spanish"}:
        return SpacyTokenizer("es_core_news_sm")

    if normalized in {"en", "english"}:
        return SpacyTokenizer("en_core_web_sm")
    if normalized in {"ja", "jp", "japanese"}:
        return JapaneseTokenizer()

    raise ValueError(f"Unsupported language: {language}")


_MODEL_LANGUAGE_MAP: dict[str, str] = {
    "en_core_web_sm": "en",
    "fr_core_news_sm": "fr",
    "es_core_news_sm": "es",
}


class SpacyTokenizer:
    def __init__(self, model_name: str) -> None:
        import spacy

        try:
            self._nlp = spacy.load(model_name)

        except OSError:
            language_code: str | None = _MODEL_LANGUAGE_MAP.get(model_name)

            if language_code is None:
                raise

            self._nlp = spacy.blank(language_code)

    def _normalize(self, token: Any) -> str:
        if token.is_space or token.is_punct or token.like_num:
            return ""

        raw: str = token.lemma_ or token.text
        normalized: str = raw.lower().strip()

        return re.sub(
            r"^[^\w]+|[^\w]+$",
            "",
            normalized,
        )

    def tokenize(self, text: str) -> set[str]:
        tokens: set[str] = set()

        for token in self._nlp(text or ""):
            normalized: str = self._normalize(token)

            if normalized:
                tokens.add(normalized)

        return tokens

    def count_words(self, text: str) -> int:
        return _count_units(token.text for token in self._nlp.make_doc(text or ""))


class IndonesianTokenizer(SpacyTokenizer):
    def __init__(self) -> None:
        import spacy

        self._nlp = spacy.blank("id")


class MandarinTokenizer:
    _chinese_re: re.Pattern[str] = re.compile(r"[\u4e00-\u9fff]")

    def __init__(
        self,
        use_opencc: bool = True,
        opencc_config: str = "t2s",
        char_fallback: bool = True,
    ) -> None:
        import jieba

        self._segment = jieba.lcut
        self._char_fallback: bool = char_fallback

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
        return bool(self._chinese_re.search(text))

    def tokenize(self, text: str) -> set[str]:
        normalized: str = self._normalize_script(text or "")

        tokens: set[str] = set()

        words: list[str] = [
            str(word)
            for word in self._segment(
                normalized,
                cut_all=False,
            )
        ]

        for word in words:
            token: str = word.strip()

            if not token:
                continue

            if self._contains_chinese(token):
                tokens.add(token)
                continue

            if self._char_fallback:
                tokens.update(ch for ch in token if self._contains_chinese(ch))

        return tokens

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
        normalized: str = token.lower().strip()

        if not normalized:
            return ""

        if normalized.isnumeric():
            return ""

        return re.sub(
            r"^[^\w]+|[^\w]+$",
            "",
            normalized,
        )

    def tokenize(self, text: str) -> set[str]:
        segmented: str = cast(
            str,
            self._segment(
                text or "",
                format="text",
            ),
        )

        tokens: set[str] = set()

        for token in segmented.split():
            normalized: str = self._normalize(token)

            if normalized:
                tokens.add(normalized)

        return tokens

    def count_words(self, text: str) -> int:
        segmented = cast(str, self._segment(text or "", format="text"))
        return _count_units(segmented.split())
