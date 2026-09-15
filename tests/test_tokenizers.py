import pytest

from anki_insights.tokenizers import (
    IndonesianTokenizer,
    JapaneseTokenizer,
    MandarinTokenizer,
    build_tokenizer,
    language_code,
)


@pytest.mark.parametrize(
    ("code", "aliases"),
    [
        ("en", ("en", "english")),
        ("fr", ("fr", "french")),
        ("es", ("es", "spanish")),
        ("id", ("id", "indonesian")),
        ("zh", ("zh", "cn", "chinese", "mandarin")),
        ("ja", ("ja", "jp", "japanese")),
        ("vi", ("vi", "vietnamese")),
    ],
)
def test_language_aliases_remain_compatible(code, aliases):
    for alias in aliases:
        assert language_code(f" \t{alias.upper()} ") == code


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


def test_indonesian_tokenizer():
    pytest.importorskip("spacy")
    tokenizer = IndonesianTokenizer()
    tokens = tokenizer.tokenize("Saya makan nasi putih.")
    assert "saya" in tokens
    assert "makan" in tokens
    assert "nasi" in tokens
    assert "putih" in tokens


def test_mandarin_tokenizer():
    pytest.importorskip("jieba")
    tokenizer = MandarinTokenizer(char_fallback=True)
    tokens = tokenizer.tokenize("你好，世界")
    assert "你好" in tokens or "你" in tokens
    assert "世界" in tokens


def test_mandarin_uses_an_independent_dictionary(monkeypatch):
    jieba = pytest.importorskip("jieba")
    monkeypatch.setattr(jieba, "lcut", lambda *args, **kwargs: ["错误"])
    assert MandarinTokenizer().tokenize("学习中文") == {"学习", "中文"}


def test_japanese_tokenizer():
    pytest.importorskip("sudachipy")
    pytest.importorskip("sudachidict_core")
    tokenizer = JapaneseTokenizer()
    tokens = tokenizer.tokenize("私は日本語を勉強しています")
    assert "日本語" in tokens
    assert "勉強" in tokens
    assert "する" in tokens


def test_spacy_falls_back_to_blank_without_model(monkeypatch):
    spacy = pytest.importorskip("spacy")
    from anki_insights.tokenizers import SpacyTokenizer

    def missing_model(name, **kwargs):
        raise OSError("model missing")

    monkeypatch.setattr(spacy, "load", missing_model)
    assert SpacyTokenizer("en_core_web_sm").tokenize("Apple apple, 123!") == {"apple"}
    with pytest.raises(OSError, match="model missing"):
        SpacyTokenizer("unknown_model")


def test_vietnamese_tokenizer():
    pytest.importorskip("underthesea")
    from anki_insights.tokenizers import VietnameseTokenizer

    tokens = VietnameseTokenizer().tokenize("học sinh học sinh")
    assert tokens == {"học_sinh"}


def test_word_counter_uses_language_rules_without_loading_a_model(monkeypatch):
    from unittest.mock import Mock

    from anki_insights.tokenizers import build_word_counter

    spacy = pytest.importorskip("spacy")
    load = Mock(side_effect=AssertionError("word counts should not load a model"))
    monkeypatch.setattr(spacy, "load", load)
    assert build_word_counter(" English ")("one one, 123") == 3
    load.assert_not_called()


def test_spacy_batch_tokenization_matches_individual_calls(monkeypatch):
    from unittest.mock import Mock

    from anki_insights.tokenizers import SpacyTokenizer

    pytest.importorskip("spacy")
    tokenizer = SpacyTokenizer("en_core_web_sm")
    texts = ["", "   ", "The children were running.", "don't RUN!", "One one, 123."]
    expected = [tokenizer.tokenize(text) for text in texts]
    pipe = Mock(wraps=tokenizer._nlp.pipe)
    monkeypatch.setattr(tokenizer._nlp, "pipe", pipe)
    assert list(tokenizer.tokenize_many(iter(texts))) == expected
    pipe.assert_called_once()


def test_known_spacy_model_keeps_full_pipeline_token_results():
    from anki_insights.tokenizers import SpacyTokenizer

    spacy = pytest.importorskip("spacy")
    pytest.importorskip("en_core_web_sm")
    texts = [
        "My younger sibling is getting married in April",
        "They feel guilty for having sinned",
        "They've signed up for dance classes despite never having danced",
        "We're going fishing at the lake tomorrow",
        "I'd gone home. He's eaten. He's a cook.",
        "I saw two dogs running. He read what I read yesterday.",
        "US us U.S. Apple apple",
        "The better runners were here. What does that mean?",
        "Don't RUN! 123 one two.",
        "",
        "   ",
    ]
    tokenizer = SpacyTokenizer("en_core_web_sm")
    full_pipeline = spacy.load("en_core_web_sm")
    expected = [tokenizer._tokens(doc) for doc in full_pipeline.pipe(texts)]
    assert list(tokenizer.tokenize_many(texts)) == expected
    assert "parser" in tokenizer._nlp.pipe_names
    assert "ner" not in tokenizer._nlp.pipe_names


def test_custom_spacy_models_keep_all_pipeline_components(tmp_path):
    from anki_insights.tokenizers import SpacyTokenizer

    spacy = pytest.importorskip("spacy")
    nlp = spacy.blank("en")
    ruler = nlp.add_pipe("attribute_ruler", name="ner")
    ruler.add(patterns=[[{"LOWER": "ran"}]], attrs={"LEMMA": "custom"})
    nlp.to_disk(tmp_path)
    assert SpacyTokenizer(str(tmp_path)).tokenize("ran") == {"custom"}
