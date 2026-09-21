import subprocess
import sys

import pytest

from anki_insights import (
    build_tokenizer,
    deck_vocabulary,
    dedup_texts,
    frequency_vocabulary,
)
from anki_insights.languages import LANGUAGES, language_code
from anki_insights.tokenizers import IndonesianTokenizer
from tests.helpers import note


def test_supported_languages_and_aliases():
    assert set(LANGUAGES) == {"en", "id", "zh"}
    for name, code in [
        ("English", "en"),
        ("indonesian", "id"),
        ("Mandarin", "zh"),
        ("cn", "zh"),
    ]:
        assert language_code(name) == code
    with pytest.raises(ValueError, match="Unsupported language"):
        build_tokenizer("unsupported")


def test_indonesian_whole_words_ignore_only_case():
    tokenizer = IndonesianTokenizer()
    assert tokenizer.tokenize("BACA baca membaca dibaca bacaan buku-buku buku!") == {
        "baca",
        "membaca",
        "dibaca",
        "bacaan",
        "buku-buku",
        "buku",
    }
    assert tokenizer.tokenize("café CAFE\u0301 ｂａｃａ baca") == {
        "café",
        "cafe\u0301",
        "ｂａｃａ",
        "baca",
    }
    assert tokenizer.tokenize("don't don’t") == {"don't", "don’t"}
    assert tokenizer.tokenize("... 😀 123") == set()


def test_indonesian_needs_no_nlp_dependencies():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from anki_insights import build_tokenizer; "
            "assert build_tokenizer('id').tokenize('Membaca') == {'membaca'}; "
            "assert 'spacy' not in sys.modules and 'jieba' not in sys.modules",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_english_uses_only_blank_spacy(monkeypatch):
    spacy = pytest.importorskip("spacy")

    def forbidden(*args, **kwargs):
        raise AssertionError("No trained models should be loaded")

    monkeypatch.setattr(spacy, "load", forbidden)
    tokenizer = build_tokenizer("en")
    assert tokenizer.tokenize("DOG dog dogs running ran run.") == {
        "dog",
        "dogs",
        "running",
        "ran",
        "run",
    }
    assert tokenizer.tokenize("café CAFE\u0301") == {"café", "cafe\u0301"}
    assert list(tokenizer.tokenize_many(["Dogs!", "RUNNING"])) == [
        {"dogs"},
        {"running"},
    ]


def test_mandarin_uses_jieba_without_script_conversion():
    pytest.importorskip("jieba")
    tokenizer = build_tokenizer("zh")
    assert tokenizer.tokenize("你好世界你好！") == {"你好", "世界"}
    assert "".join(sorted(tokenizer.tokenize("學習"))) != "".join(
        sorted(tokenizer.tokenize("学习"))
    )
    assert tokenizer.tokenize("Apple APPLE") == {"apple"}


@pytest.mark.parametrize(
    ("language", "dependency", "texts"),
    [
        ("id", None, ["<b>BACA</b><br>buku-buku", "baca buku-buku", "membaca"]),
        ("en", "spacy", ["<b>DOG</b> dogs", "dog dogs", "running"]),
        ("zh", "jieba", ["<b>你好</b>世界", "你好世界", "学习"]),
    ],
)
def test_dedup_and_inventories_share_tokens(language, dependency, texts):
    if dependency:
        pytest.importorskip(dependency)
    tokenizer = build_tokenizer(language)
    result = dedup_texts(texts, tokenizer)
    inventory = deck_vocabulary(
        [note(i, text) for i, text in enumerate(texts)], tokenizer
    )
    assert (
        result.seen_tokens
        == set(inventory.words)
        == set(frequency_vocabulary(texts, tokenizer))
    )
    assert result.keep_ids == [1, 3]
    assert result.duplicate_ids == [2]


def test_markup_does_not_add_words_and_missing_fields_fail():
    tokenizer = IndonesianTokenizer()
    assert dedup_texts(
        ["<b>BACA</b>", "{{c1::baca::hint}}[sound:file.mp3]"], tokenizer
    ).duplicate_ids == [2]
    with pytest.raises(ValueError):
        deck_vocabulary([{"noteId": 1, "fields": {}}], tokenizer)
