import re
from html.parser import HTMLParser


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        elif (
            tag in {"br", "div", "p", "li", "td", "tr", "img", "audio", "video"}
            and not self.hidden
        ):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        elif tag in {"div", "p", "li", "td", "tr"} and not self.hidden:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def normalize_whitespace(text):
    return re.sub(r"\s+", " ", text).strip()


def visible_text(text):
    parser = VisibleText()
    parser.feed(text or "")
    parser.close()
    return re.sub(r"\[sound:[^\]]*\]", " ", "".join(parser.parts))


def cloze_text(text):
    return re.sub(r"{{c\d+::(.*?)(?:::[^{}]*?)?}}", r"\1", text)
