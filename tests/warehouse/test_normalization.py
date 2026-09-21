import pytest

from anki_insights.warehouse.normalization import (
    ISSUE_PREFIX,
    business_tags,
    clean_text,
    normalize_hanzi,
)


@pytest.mark.parametrize(
    "value",
    [
        "你好",
        " 你 好！",
        "<b>你</b><br>好？",
        "你\u200b好\ufeff。",
        "你好\ufe0f",
        "你&nbsp;好",
    ],
)
def test_hanzi_normalization(value):
    assert normalize_hanzi(value) == "你好"


def test_normalization_keeps_meaningful_characters_and_raw_html_mode():
    assert normalize_hanzi("臺灣") != normalize_hanzi("台湾")
    assert normalize_hanzi("Ａ１２你", False) == "A12你"
    assert normalize_hanzi("<br>&nbsp;？！") is None
    assert clean_text("<literal>&amp;", False) == "<literal>&amp;"
    assert clean_text("<b>Cafe\u0301</b>&amp; tea", True) == "Café& tea"


def test_tags_are_sets_and_emoji_sequences_are_preserved():
    tags = "👩‍💻 ☁️ 💎 🦈"
    assert business_tags(tags) == business_tags("🦈 💎 ☁️ 👩‍💻 💎")
    assert business_tags(tags + " " + ISSUE_PREFIX + "tag_mismatch") == business_tags(
        tags
    )
    assert business_tags("☁️") != business_tags("☁")
    assert business_tags("💎 🦈") != business_tags("💎")
    assert business_tags("token_duplicate 💎 🦈") == business_tags("💎 🦈")


@pytest.mark.parametrize(
    "invisible",
    [
        "\u034f",
        "\u115f",
        "\u1160",
        "\u17b4",
        "\u17b5",
        "\u180b",
        "\u180c",
        "\u180d",
        "\u180f",
        "\u3164",
        "\uffa0",
    ],
)
def test_invisible_marks_do_not_split_hanzi_matches(invisible):
    assert normalize_hanzi("你" + invisible + "好") == "你好"
