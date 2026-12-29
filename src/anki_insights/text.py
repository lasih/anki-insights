import re
from html.parser import HTMLParser

_BLOCKS = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "div",
        "dl",
        "dt",
        "dd",
        "fieldset",
        "figure",
        "figcaption",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
        "ul",
    ]
)
_BREAKS = _BLOCKS | {"br", "hr", "img", "audio", "video"}
_CLOZE = re.compile(r"{{c\d+::((?:(?!{{c\d+::|}}).)*)}}", re.DOTALL)


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        elif tag in _BREAKS and not self.hidden:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in _BLOCKS and not self.hidden:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def normalize_whitespace(text):
    return re.sub(r"\s+", " ", text).strip()


def visible_text(text):
    text = text or ""
    if "<" in text or "&" in text:
        parser = VisibleText()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    if "[sound:" in text:
        text = re.sub(r"\[sound:[^\]]*\]", " ", text)
    return text


def cloze_text(text):
    # Unwrap the innermost clozes first so nested hints never become words.
    while "{{c" in text:
        text, count = _CLOZE.subn(lambda m: m[1].partition("::")[0], text)
        if not count:
            break
    return text


def front_text(value: str) -> str:
    """Extract the visible words, including answers hidden in clozes."""
    return cloze_text(visible_text(value))
