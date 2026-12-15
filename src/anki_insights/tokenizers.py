import re
import unicodedata

import jieba

jieba.setLogLevel("ERROR")


class MandarinTokenizer:
    def segment(self, text: str) -> list[str]:
        return jieba.lcut(text)


def _written_words(text: str) -> set[str]:
    text = unicodedata.normalize("NFC", text).casefold()
    return set(re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", text, re.UNICODE))


def words_many(texts, language):
    if language == "zh":
        tokenizer = MandarinTokenizer()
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
