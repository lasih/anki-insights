import pytest

from anki_insights.normalization import IndonesianNormalizer, Lexeme, LexicalNormalizer
from anki_insights.tokenization import analyzed_notes
from tests.helpers import ExampleNormalizer, note


@pytest.fixture
def indonesian():
    return IndonesianNormalizer(
        {
            "belajar": "ajar",
            "mengajar": "ajar",
            "pelajaran": "ajar",
            "makanan": "makan",
            "memakan": "makan",
            "sepatunya": "sepatu",
            "menjual": "jual",
            "dijual": "jual",
            "mengambil": "ambil",
            "mengirimkan": "kirim",
            "mengirimi": "kirim",
            "bukunya": "buku",
            "tamu": "tamu",
            "kamu": "kamu",
            "menang": "menang",
            "akhirnya": "akhir",
            "mengapa": "apa",
            "menurut": "turut",
            "menarik": "tarik",
            "nasnya": "nas",
            "pasnya": "pas",
            "mencintai": "cinta",
            "menyukai": "suka",
            "mengajari": "ajar",
            "sininya": "sini",
        }
    )


@pytest.mark.parametrize(
    ("form", "lemma", "root"),
    [
        ("belajar", "belajar", "ajar"),
        ("pelajaran", "pelajaran", "ajar"),
        ("mengajar", "ajar", "ajar"),
        ("makanan", "makanan", "makan"),
        ("memakan", "makan", "makan"),
        ("sepatuku", "sepatu", "sepatu"),
        ("sepatumu", "sepatu", "sepatu"),
        ("menjual", "jual", "jual"),
        ("dijual", "jual", "jual"),
        ("diambil", "ambil", "ambil"),
        ("diambilnya", "ambil", "ambil"),
        ("mengirimkan", "kirimkan", "kirim"),
        ("mengirimiku", "kirimi", "kirim"),
        ("menang", "menang", "menang"),
        ("tamu", "tamu", "tamu"),
        ("kamu", "kamu", "kamu"),
        ("buku", "buku", "buku"),
        ("akhirnya", "akhirnya", "akhir"),
        ("unknownnya", "unknownnya", "unknownnya"),
        ("mengapa", "mengapa", "apa"),
        ("menurutku", "menurut", "turut"),
        ("menarik", "menarik", "tarik"),
        ("paskah", "paskah", "paskah"),
        ("naskah", "naskah", "naskah"),
        ("adalah", "adalah", "adalah"),
        ("apakah", "apa", "apa"),
        ("tahukah", "tahu", "tahu"),
        ("pas-kah", "pas", "pas"),
        ("dicintai", "cintai", "cinta"),
        ("dicintainya", "cintai", "cinta"),
        ("disukai", "sukai", "suka"),
        ("diajari", "ajari", "ajar"),
        ("disini", "disini", "disini"),
        ("dimana", "dimana", "dimana"),
    ],
)
def test_indonesian_preserves_derivations_and_normalizes_validated_forms(
    indonesian, form, lemma, root
):
    word = indonesian.analyze(form)
    assert (word.form, word.lemma, word.root) == (form, lemma, root)


def test_indonesian_keeps_voice_and_clitic_evidence(indonesian):
    assert indonesian.analyze("menjual").grammar == "Voice=Act"
    assert indonesian.analyze("dijual").grammar == "Voice=Pass"
    assert indonesian.analyze("sepatuku").grammar == "Clitic=ku"


@pytest.mark.parametrize(
    ("form", "lemma", "root", "grammar"),
    [
        ("memangku", "pangku", "pangku", "Voice=Act"),
        ("memangkulah", "pangku", "pangku", "Clitic=lah|Voice=Act"),
        ("selaku", "selaku", "laku", ""),
        ("selakulah", "selaku", "laku", "Clitic=lah"),
        ("terpaku", "terpaku", "paku", ""),
        ("terpakulah", "terpaku", "paku", "Clitic=lah"),
        ("akhirnyalah", "akhirnya", "akhir", "Clitic=lah"),
        ("sepatukulah", "sepatu", "sepatu", "Clitic=kulah"),
        ("menurutkulah", "menurut", "turut", "Clitic=kulah"),
        ("bukulah", "buku", "buku", "Clitic=lah"),
        ("tamulah", "tamu", "tamu", "Clitic=lah"),
        ("kamulah", "kamu", "kamu", "Clitic=lah"),
    ],
)
def test_clitic_splits_respect_whole_words_and_inner_boundaries(
    indonesian, form, lemma, root, grammar
):
    lookup = {
        **indonesian.lookup,
        "memangnya": "memang",
        "memangku": "pangku",
        "selanya": "sela",
        "selaku": "laku",
        "menerpa": "terpa",
        "terpaku": "paku",
    }
    assert IndonesianNormalizer(lookup).analyze(form) == Lexeme(
        form, lemma, root, grammar
    )


@pytest.mark.parametrize(
    "suffix", ["nya", "ku", "mu", "lah", "nyalah", "kulah", "mulah"]
)
def test_contradictory_whole_word_evidence_cannot_become_clitic_coverage(suffix):
    normalizer = IndonesianNormalizer({"host": "host", "host" + suffix: "different"})
    word = normalizer.analyze("host" + suffix)
    assert word.lemma == word.form
    assert word.root == "different"
    assert "Clitic=" not in word.grammar


def test_real_indonesian_lookup_uses_string_keys():
    pytest.importorskip("spacy")
    pytest.importorskip("spacy_lookups_data")
    normalizer = LexicalNormalizer("id")
    words = {
        word.form: word
        for word in normalizer.analyze("Saya menjual dua makanan dan sepatuku.")
    }
    assert words["menjual"].lemma == "jual"
    assert words["makanan"].lemma == "makanan"
    assert words["makanan"].root == "makan"
    assert words["sepatuku"].lemma == "sepatu"
    assert words["dua"].lemma == "dua"
    assert "lookup_sha256" in normalizer.profile


def test_english_uses_contextual_lemmas_and_keeps_number_words():
    pytest.importorskip("spacy")
    pytest.importorskip("en_core_web_sm")
    normalizer = LexicalNormalizer("en")
    words = {
        word.form: word
        for word in normalizer.analyze("The two dogs were running. I went home.")
    }
    assert words["dogs"].lemma == "dog"
    assert words["were"].lemma == "be"
    assert words["running"].lemma == "run"
    assert words["went"].lemma == "go"
    assert words["two"].lemma == "two"
    assert "Tense=Past" in words["went"].grammar


def test_model_missing_does_not_silently_fall_back(monkeypatch):
    spacy = pytest.importorskip("spacy")

    def fail(*args, **kwargs):
        raise OSError("missing")

    monkeypatch.setattr(spacy, "load", fail)
    with pytest.raises(ValueError, match="requires en_core_web_sm"):
        LexicalNormalizer("en")


def test_typography_is_normalized_before_contextual_analysis():
    pytest.importorskip("spacy")
    pytest.importorskip("en_core_web_sm")
    normalizer = LexicalNormalizer("en")
    assert normalizer.analyze("I don’t like cafe\u0301.") == normalizer.analyze(
        "I don't like café."
    )
    words = {w.form: w for w in normalizer.analyze("I don’t know.")}
    assert words["n't"].lemma == "not"


@pytest.mark.parametrize("text", ["I'd gone home.", "He's eaten."])
def test_ambiguous_contractions_do_not_assert_the_wrong_expansion(text):
    pytest.importorskip("spacy")
    pytest.importorskip("en_core_web_sm")
    words = LexicalNormalizer("en").analyze(text)
    contractions = [word for word in words if word.form in {"'s", "'d"}]
    assert len(contractions) == 1
    assert contractions[0].lemma == contractions[0].form
    assert "Ambiguous=Yes" in contractions[0].grammar


def test_mandarin_keeps_written_zero_and_extended_han_characters():
    pytest.importorskip("jieba")
    words = LexicalNormalizer("zh").analyze("〇 零 𠮷 𠀀 123 😀")
    assert {word.form for word in words} == {"〇", "零", "𠮷", "𠀀"}


@pytest.mark.parametrize(
    ("language", "dependencies", "text", "expected"),
    [
        ("zh", ("jieba", "opencc"), "我喜歡學習中文。", {"我", "喜欢", "学习", "中文"}),
        (
            "ja",
            ("sudachipy", "sudachidict_core"),
            "猫が食べた。",
            {"猫", "が", "食べる", "た"},
        ),
        ("vi", ("underthesea",), "Tôi là sinh viên.", {"tôi", "là", "sinh_viên"}),
    ],
)
def test_native_segmenters_work_in_shared_normalization(
    language, dependencies, text, expected
):
    for dependency in dependencies:
        pytest.importorskip(dependency)
    normalizer = LexicalNormalizer(language)
    words = normalizer.analyze(text)
    assert {word.form for word in words} == expected
    assert all(word.form == word.lemma == word.root for word in words)
    if language == "ja":
        assert "sudachidict-core" in normalizer.profile


def test_note_analysis_preserves_order_and_uses_bounded_batches():
    class RecordingNormalizer(ExampleNormalizer):
        batch_sizes = []

        def analyze_many(self, texts):
            self.batch_sizes.append(len(texts))
            assert all(text.startswith("<b>") for text in texts)
            return super().analyze_many(texts)

    normalizer = RecordingNormalizer()
    notes = (note(i, f"<b>word{i}</b>") for i in range(258))
    rows = list(analyzed_notes(notes, normalizer))
    assert normalizer.batch_sizes == [256, 2]
    assert rows == [
        (i, f"word{i}", [Lexeme(f"word{i}", f"word{i}", f"word{i}")])
        for i in range(258)
    ]


@pytest.mark.parametrize("difference", [-1, 1])
def test_note_analysis_rejects_missing_or_extra_results_in_later_batches(difference):
    class MismatchedNormalizer(ExampleNormalizer):
        def analyze_many(self, texts):
            results = list(super().analyze_many(texts))
            if len(texts) < 256:
                results = results[:-1] if difference < 0 else [*results, results[-1]]
            return iter(results)

    rows = analyzed_notes(
        (note(i, f"word{i}") for i in range(258)), MismatchedNormalizer()
    )
    for i in range(256):
        assert next(rows)[0] == i
    with pytest.raises(ValueError, match="zip"):
        list(rows)


@pytest.mark.parametrize("fields", [{}, {"Front": {"value": None}}])
def test_note_analysis_rejects_missing_or_invalid_fields(fields):
    with pytest.raises(ValueError, match="Note 7 .* field"):
        list(analyzed_notes([{"noteId": 7, "fields": fields}], ExampleNormalizer()))
