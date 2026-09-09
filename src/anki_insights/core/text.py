"""Display-text extraction for audits; legacy dedup normalization stays stable."""

from __future__ import annotations

import re
from html.parser import HTMLParser

from anki_insights.core.html_utils import normalize_whitespace


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag in {"br", "div", "p", "li", "tr", "hr"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"div", "p", "li", "tr"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def visible_text(raw: str) -> str:
    raw = re.sub(r"\[sound:[^\]]+\]", " ", raw)
    raw = re.sub(r"\{\{c\d+::(.*?)(?:::[^{}]*?)?\}\}", r"\1", raw, flags=re.DOTALL)
    parser = _VisibleText()
    parser.feed(raw)
    parser.close()
    return normalize_whitespace("".join(parser.parts))


def count_words(text: str, language: str = "en") -> int:
    """Count occurrences, including repeated words, with Mandarin segmentation."""
    text = visible_text(text)
    if language.lower() in {"zh", "cn", "mandarin", "chinese"}:
        import jieba

        return sum(1 for word in jieba.lcut(text) if any(c.isalnum() for c in word))
    return len(text.split())
