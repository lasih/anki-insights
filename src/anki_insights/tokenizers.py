import re
import unicodedata

import jieba

jieba.setLogLevel("ERROR")


class MandarinTokenizer:
    def segment(self, text: str) -> list[str]:
        return jieba.lcut(text)


def words(text: str, language: str) -> set[str]:
    text = unicodedata.normalize("NFC", text).casefold()
    if language == "zh":
        parts = MandarinTokenizer().segment(text)
    else:
        parts = re.findall(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", text, re.UNICODE)
    return {part.strip() for part in parts if any(c.isalpha() for c in part)}
