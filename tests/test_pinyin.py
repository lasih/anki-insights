import pytest

from anki_insights.pinyin import PinyinConverter


@pytest.fixture(scope="module")
def converter():
    pytest.importorskip("jieba")
    pytest.importorskip("pypinyin")
    pytest.importorskip("pypinyin_dict")
    return PinyinConverter()


@pytest.mark.parametrize(
    ("front", "expected"),
    [
        ("你好你好", "ni2 hao3 ni2 hao3"),
        ("你好吗", "ni2 hao3 ma5"),
        ("妈妈", "ma1 ma5"),
        ("一杯", "yi4 bei1"),
        ("一个", "yi2 ge4"),
        ("不是", "bu2 shi4"),
        ("很好", "hen2 hao3"),
        ("看一看", "kan4 yi5 kan4"),
        ("好不好", "hao3 bu5 hao3"),
        ("第一", "di4 yi1"),
        ("一二三", "yi1 er4 san1"),
        ("一不小心", "yi2 bu4 xiao3 xin1"),
        ("你，好", "ni3 ， hao3"),
        ("你好 Anki 2026", "ni2 hao3 Anki 2026"),
        ("银行", "yin2 hang2"),
        ("重庆", "chong2 qing4"),
        ("女绿", "nv3 lv4"),
        ("<b>你好</b>[sound:hello.mp3] {{c1::吗::hint}}", "ni2 hao3 ma5"),
        ("<br>[sound:x.mp3]", ""),
    ],
)
def test_numbered_pinyin_uses_ordered_words_visible_front_and_phrase_readings(
    converter, front, expected
):
    assert converter.convert(front) == expected


def test_unknown_hanzi_is_rejected_instead_of_written_as_fake_pinyin(
    converter, monkeypatch
):
    monkeypatch.setattr(converter, "_convert", lambda words, **kwargs: ["你"])
    with pytest.raises(ValueError, match="No pinyin reading"):
        converter.convert("你")
