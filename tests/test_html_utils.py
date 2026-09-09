from anki_insights.html_utils import normalize_whitespace, strip_html


def test_strip_html_removes_tags():
    assert strip_html("<b>Hello</b> <i>World</i>") == "Hello World"


def test_strip_html_unescapes_entities():
    entity = "Tom " + chr(38) + "amp; Jerry"
    assert strip_html(entity) == "Tom " + chr(38) + " Jerry"


def test_strip_html_empty_string():
    assert strip_html("") == ""


def test_normalize_whitespace_collapses_runs():
    assert normalize_whitespace("  Hello   world  ") == "Hello world"


def test_normalize_whitespace_empty_string():
    assert normalize_whitespace("") == ""


def test_normalize_whitespace_tabs_and_newlines():
    assert normalize_whitespace("Hello\tworld\nnext") == "Hello world next"
