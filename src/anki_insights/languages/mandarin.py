"""Mandarin word segmentation, list comparison and spoken-tone pinyin."""

import re
import unicodedata
from functools import cache

from ..text import front_text, normalize_whitespace
from .base import GeneratedField, Language

_SYLLABLE = re.compile(r"[a-züê]+[1-5]", re.IGNORECASE)


def _spoken_boundaries(text: str, syllables: list[str]) -> list[str]:
    """Apply 一/不 and third-tone rules across adjacent Jieba word boundaries.

    Pypinyin already handles sandhi within words. Punctuation, whitespace and
    non-pinyin text break a run. Prosodic grouping beyond words is not inferred.
    """
    original = syllables.copy()
    for index, (char, syllable) in enumerate(zip(text, original, strict=True)):
        previous_char = text[index - 1] if index else ""
        next_char = text[index + 1] if index + 1 < len(text) else ""
        following = original[index + 1] if index + 1 < len(text) else ""
        if not _SYLLABLE.fullmatch(syllable):
            continue
        if char in "一不":
            if char == "不" and syllable.endswith("5"):
                continue
            if (
                previous_char
                and previous_char == next_char
                and previous_char not in "零〇一二三四五六七八九十百千万亿"
                and _SYLLABLE.fullmatch(original[index - 1])
                and _SYLLABLE.fullmatch(following)
            ):
                syllables[index] = syllable[:-1] + "5"  # 看一看 / 好不好
            elif char == "一" and (
                previous_char == "第"
                or next_char in {"月", "楼", "樓"}
                or text[index + 1 : index + 3] in {"年级", "年級"}
                or next_char == "班"
                and text[max(0, index - 2) : index] in {"年级", "年級"}
                or next_char in {"号", "號"}
                and previous_char not in {"大", "小"}
                or previous_char == "月"
                and next_char == "日"
                or previous_char in "零〇一二三四五六七八九十百千万亿"
                and bool(previous_char)
                or next_char in "零〇一二三四五六七八九十百千万亿"
                and bool(next_char)
            ):
                syllables[index] = "yi1"  # ordinals and number sequences
            elif _SYLLABLE.fullmatch(following):
                if char == "不":
                    syllables[index] = "bu2" if following.endswith("4") else "bu4"
                elif following.endswith("4"):
                    syllables[index] = "yi2"
                elif following[-1] in "123":
                    syllables[index] = "yi4"
    for index in range(len(text) - 1):
        if text[index : index + 2] in {"关系", "關係"}:
            syllables[index + 1] = "xi5"
        if text[index : index + 3] in {"对不起", "對不起"}:
            syllables[index + 1] = "bu5"
        if text[index : index + 3] in {"睡不着", "睡不著", "睡得着", "睡得著"}:
            if text[index + 1] == "得":
                syllables[index + 1] = "de5"
            syllables[index + 2] = "zhao2"
    # Use the result after lexical sandhi, so established word groups stay intact.
    for index in range(len(syllables) - 1):
        if (
            _SYLLABLE.fullmatch(syllables[index])
            and syllables[index].endswith("3")
            and _SYLLABLE.fullmatch(syllables[index + 1])
            and syllables[index + 1].endswith("3")
        ):
            syllables[index] = syllables[index][:-1] + "2"
    return syllables


class MandarinTokenizer:
    def __init__(self, vocabulary=None):
        import jieba

        jieba.setLogLevel("ERROR")
        self._tokenizer = jieba
        if vocabulary is not None:
            self._tokenizer = jieba.Tokenizer()
            for word in sorted(vocabulary):
                self._tokenizer.add_word(word)

    def segment(self, text: str) -> list[str]:
        return self._tokenizer.lcut(text)


@cache
def _load_readings():
    # These dictionaries are process-wide. Loading them again is expensive.
    from pypinyin import load_phrases_dict
    from pypinyin_dict.phrase_pinyin_data import large_pinyin

    large_pinyin.load()
    load_phrases_dict({"认识": [["rèn"], ["shi"]], "認識": [["rèn"], ["shi"]]})


class PinyinConverter:
    def __init__(self) -> None:
        try:
            from pypinyin import Style, lazy_pinyin

            _load_readings()
            self._tokenizer = MandarinTokenizer()
        except ImportError as exc:
            raise ValueError(
                "Install the project dependencies: pip install -e '.[zh]'"
            ) from exc
        self._convert = lazy_pinyin
        self._style = Style.TONE3

    def convert(self, front: str) -> str:
        text = normalize_whitespace(front_text(front))
        if text and not any(
            unicodedata.name(char, "").startswith(
                ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH")
            )
            for char in text
        ):
            raise ValueError("Front contains no Chinese characters")
        words = self._tokenizer.segment(text)
        syllables = self._convert(
            words,
            style=self._style,
            neutral_tone_with_five=True,
            tone_sandhi=True,
            # Pypinyin accepts per-character lists, despite its narrower annotation.
            errors=lambda value: list(value),  # type: ignore[arg-type,return-value]
        )
        if len(syllables) != len(text):
            raise ValueError(
                "Pinyin could not align the Front characters with syllables"
            )
        syllables = _spoken_boundaries(text, syllables)
        # Keep contiguous non-Chinese text intact (e.g. Anki, 2026, punctuation).
        output: list[str] = []
        literal = ""
        for char, syllable in zip(text, syllables, strict=True):
            if syllable == char:
                if unicodedata.name(char, "").startswith(
                    ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH")
                ):
                    raise ValueError(f"No pinyin reading for {char!r}")
                literal += char
            else:
                if literal:
                    output.append(literal)
                    literal = ""
                output.append(syllable)
        if literal:
            output.append(literal)
        return normalize_whitespace(" ".join(output))


class Mandarin(Language):
    name = "Mandarin"
    word_modules = ("jieba",)
    field_modules = ("pypinyin", "pypinyin_dict")
    default_model = "Lang::Mandarin"
    generated_field = GeneratedField("Pinyin", lambda: PinyinConverter().convert)

    def words_many(self, texts, vocabulary=None):
        return self._segment(texts, MandarinTokenizer(vocabulary))

    @staticmethod
    def _segment(texts, tokenizer):
        for text in texts:
            text = unicodedata.normalize("NFC", text).casefold()
            yield {
                part.strip()
                for part in tokenizer.segment(text)
                if any(c.isalpha() for c in part)
            }

    def read_source(self, text):
        result = {}
        for line in text.splitlines():
            entry = unicodedata.normalize("NFC", line).strip().casefold()
            if not entry:
                continue
            if any(char.isspace() for char in entry):
                raise ValueError("Mandarin word lists must contain one word per line")
            entry = re.sub(r"\d+$", "", entry)
            if entry:
                result[entry] = None
        return list(result)

    def comparison_matcher(self, targets):
        tokenizer = MandarinTokenizer(targets)
        return lambda fronts: self._segment(fronts, tokenizer)
