from __future__ import annotations

import re
import warnings
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING, Any, Protocol, cast

if TYPE_CHECKING:
    from spacy.language import Language
    from spacy.tokens import Token

_CHINESE_RE: re.Pattern[str] = re.compile(r"[\u4e00-\u9fff]")
_NON_WORD_EDGES_RE: re.Pattern[str] = re.compile(r"^[^\w]+|[^\w]+$")


class Tokenizer(Protocol):
    def tokenize(self, text: str) -> set[str]: ...


def build_tokenizer(language: str) -> Tokenizer:
    """Create a language tokenizer, loading dependencies only when needed."""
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


def _strip_non_word_edges(text: str) -> str:
    """Remove leading/trailing non-word characters from a token."""
    return _NON_WORD_EDGES_RE.sub("", text)


class SpacyTokenizer:
    def __init__(self, model_name: str) -> None:
        import spacy

        self.model_name = model_name
        self.uses_lemmas = True
        try:
            self._nlp: Language = spacy.load(model_name)

        except OSError:
            language_code: str | None = _MODEL_LANGUAGE_MAP.get(model_name)

            if language_code is None:
                raise

            self._nlp = spacy.blank(language_code)
            self.uses_lemmas = False
            warnings.warn(
                f"spaCy model '{model_name}' is not installed; using surface words "
                f"without lemmatization. Install with: python -m spacy download "
                f"{model_name}",
                UserWarning,
                stacklevel=2,
            )

    def _normalize(self, token: Token) -> str:
        if token.is_space or token.is_punct or token.like_num:
            return ""

        raw: str = token.lemma_ or token.text
        normalized: str = raw.lower().strip()

        return _strip_non_word_edges(normalized)

    def tokenize(self, text: str) -> set[str]:
        return {
            normalized
            for token in self._nlp(text or "")
            if (normalized := self._normalize(token))
        }

    def tokenize_many(self, texts: Iterable[str]) -> Iterator[set[str]]:
        """Run spaCy's pipeline in bounded batches without altering normalization."""
        for doc in self._nlp.pipe((text or "" for text in texts), batch_size=128):
            yield {
                normalized for token in doc if (normalized := self._normalize(token))
            }


class IndonesianTokenizer:
    def __init__(self) -> None:
        import spacy

        self._nlp: Language = spacy.blank("id")

    def _normalize(self, token: Token) -> str:
        if token.is_space or token.is_punct or token.like_num:
            return ""

        normalized: str = token.text.lower().strip()

        return _strip_non_word_edges(normalized)

    def tokenize(self, text: str) -> set[str]:
        tokens: set[str] = set()

        for token in self._nlp(text or ""):
            normalized: str = self._normalize(token)

            if normalized:
                tokens.add(normalized)

        return tokens


class MandarinTokenizer:
    def __init__(
        self,
        use_opencc: bool = True,
        opencc_config: str = "t2s",
        char_fallback: bool = True,
    ) -> None:
        import jieba

        self._jieba = jieba
        self._char_fallback: bool = char_fallback
        self._converter: Any | None = None
        if use_opencc:
            try:
                from opencc import OpenCC
            except ImportError:
                warnings.warn(
                    "OpenCC is unavailable; traditional characters will not be "
                    "normalized. Install opencc-python-reimplemented.",
                    UserWarning,
                    stacklevel=2,
                )
            else:
                self._converter = OpenCC(opencc_config)

    def _normalize_script(self, text: str) -> str:
        if self._converter is not None:
            return str(self._converter.convert(text))

        return text

    def _contains_chinese(self, text: str) -> bool:
        return bool(_CHINESE_RE.search(text))

    def tokenize(self, text: str) -> set[str]:
        normalized: str = self._normalize_script(text or "")

        tokens: set[str] = set()

        words: list[str] = [
            str(word)
            for word in self._jieba.lcut(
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

    def _normalize(self, morpheme: Any) -> str:
        surface = morpheme.surface().strip()

        if not surface:
            return ""

        if surface.isnumeric():
            return ""

        if all(not c.isalnum() and not self._is_japanese(c) for c in surface):
            return ""

        normalized = cast(str, morpheme.dictionary_form())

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


class VietnameseTokenizer:
    def _normalize(self, token: str) -> str:
        normalized: str = token.lower().strip()

        if not normalized:
            return ""

        if normalized.isnumeric():
            return ""

        return _strip_non_word_edges(normalized)

    def tokenize(self, text: str) -> set[str]:
        from underthesea import word_tokenize

        segmented: str = cast(
            str,
            word_tokenize(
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
