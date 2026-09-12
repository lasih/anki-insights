from __future__ import annotations

import html
import re
from html.parser import HTMLParser

from .anki import AnkiNote
from .tokenizers import build_word_counter


def field_value(note: AnkiNote, name: str = "Front") -> str:
    fields = note.get("fields")
    if not isinstance(fields, dict):
        return ""
    field = fields.get(name)
    return str(field.get("value", "")) if isinstance(field, dict) else ""


class HTMLStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_data(self) -> str:
        return "".join(self._parts)


def strip_html(text: str) -> str:
    stripper = HTMLStripper()
    stripper.feed(html.unescape(text or ""))
    return stripper.get_data()


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


class _VisibleText(HTMLParser):
    """Keep inline words intact while separating block elements and breaks."""

    _breaks = {
        "br",
        "p",
        "div",
        "li",
        "ul",
        "ol",
        "table",
        "tr",
        "td",
        "th",
        "hr",
        "section",
        "article",
        "blockquote",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "pre",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self.hidden += 1
        elif tag in self._breaks and not self.hidden:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in self._breaks and not self.hidden:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def visible_text(front: str) -> str:
    """Extract front text, ignoring markup, scripts, styles and sound markers."""
    parser = _VisibleText()
    parser.feed(front or "")
    parser.close()
    return re.sub(r"\[sound:[^\]]*\]", " ", "".join(parser.parts))


def count_words(front: str, language: str | None = None) -> int:
    """Count visible words, preserving repeats; use language-specific segmentation.

    With no language, use whitespace. Mandarin uses Jieba, Japanese Sudachi,
    Vietnamese Underthesea, and English/French/Spanish/Indonesian spaCy.
    """
    return build_word_counter(language)(visible_text(front))
