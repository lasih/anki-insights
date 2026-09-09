import importlib.util

import pytest

from anki_insights.tokenizers import (
    IndonesianTokenizer,
    JapaneseTokenizer,
    MandarinTokenizer,
    build_tokenizer,
)


def test_build_tokenizer_supports_french(monkeypatch):
    class DummySpacyTokenizer:
        def __init__(self, model_name: str) -> None:
            self.model_name = model_name

        def tokenize(self, text: str):
            return {"bonjour"}

    monkeypatch.setattr("anki_insights.tokenizers.SpacyTokenizer", DummySpacyTokenizer)
    tokenizer = build_tokenizer("fr")
    assert tokenizer.tokenize("Bonjour") == {"bonjour"}


def test_build_tokenizer_rejects_unsupported_language():
    with pytest.raises(ValueError, match="Unsupported language"):
        build_tokenizer("pt")


def test_build_tokenizer_supports_vietnamese(monkeypatch):
    class DummyVietnameseTokenizer:
        def tokenize(self, text: str):
            return {"xin", "chao"}

    monkeypatch.setattr(
        "anki_insights.tokenizers.VietnameseTokenizer", DummyVietnameseTokenizer
    )
    tokenizer = build_tokenizer("vi")
    assert tokenizer.tokenize("Xin chao") == {"xin", "chao"}


@pytest.mark.skipif(
    importlib.util.find_spec("spacy") is None,
    reason="spacy not installed",
)
def test_indonesian_tokenizer():
    tokenizer = IndonesianTokenizer()
    tokens = tokenizer.tokenize("Saya makan nasi putih.")
    assert "saya" in tokens
    assert "makan" in tokens
    assert "nasi" in tokens
    assert "putih" in tokens


@pytest.mark.skipif(
    importlib.util.find_spec("jieba") is None,
    reason="jieba not installed",
)
def test_mandarin_tokenizer():
    tokenizer = MandarinTokenizer(char_fallback=True)
    tokens = tokenizer.tokenize("你好，世界")
    assert "你好" in tokens or "你" in tokens
    assert "世界" in tokens


@pytest.mark.skipif(
    importlib.util.find_spec("sudachipy") is None,
    reason="sudachipy not installed",
)
def test_japanese_tokenizer():
    tokenizer = JapaneseTokenizer()
    tokens = tokenizer.tokenize("私は日本語を勉強しています")
    assert "日本語" in tokens
    assert "勉強" in tokens
    assert "する" in tokens
