from __future__ import annotations

import re
from html.parser import HTMLParser

from .tokenizers import build_word_counter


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
        "img",
        "audio",
        "video",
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
    text = front or ""
    if "<" in text or "&" in text:
        parser = _VisibleText()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    return re.sub(r"\[sound:[^\]]*\]", " ", text)


_CLOZE_MARKER = re.compile(r"{{c\d+::|::|}}")


def cloze_text(text: str) -> str:
    """Retain cloze bodies, including nested bodies, and omit labels and hints.

    Call after extracting visible HTML text so attribute values containing
    double colons cannot be mistaken for hint delimiters.
    """
    parts: list[str] = []
    hints: list[bool] = []
    hidden = position = 0
    for match in _CLOZE_MARKER.finditer(text):
        if not hidden:
            parts.append(text[position : match.start()])
        marker = match.group()
        if marker.startswith("{{c"):
            hints.append(False)
        elif marker == "::" and hints:
            if not hints[-1]:
                hints[-1] = True
                hidden += 1
        elif marker == "}}" and hints:
            hidden -= hints.pop()
        elif not hidden:
            parts.append(marker)
        position = match.end()
    if not hidden:
        parts.append(text[position:])
    return "".join(parts)


def count_words(front: str, language: str | None = None) -> int:
    """Count visible words, preserving repeats; optionally segment by language."""
    return build_word_counter(language)(cloze_text(visible_text(front)))
