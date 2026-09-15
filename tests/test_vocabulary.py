from unittest.mock import Mock

import pytest

from anki_insights import (
    build_vocabulary_tokenizer,
    deck_vocabulary,
    export_deck_vocabulary,
    export_missing_words,
    find_missing_words,
    frequency_vocabulary,
    import_frequency_vocabulary,
    load_words,
    save_words,
)
from tests.helpers import DummyTokenizer, note


def test_deck_inventory_cleans_fields_and_ignores_back():
    result = deck_vocabulary(
        iter(
            [
                note(
                    1,
                    "<b>Apple</b><div>pear</div>[sound:audio.mp3]"
                    "<script>hidden</script><style>hidden</style>"
                    '<img src="picture.png">{{c1::banana::hint}}',
                    "translation",
                ),
                note(2, "pear &amp; café"),
                note(3, "CAFE\u0301"),
                note(4, "<br>"),
            ]
        ),
        DummyTokenizer(),
    )
    assert result.words == ["apple", "banana", "café", "pear"]
    assert result.total_notes == 4
    assert result.empty_notes == 1


def test_refresh_combines_decks_without_mutating_anki(client, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    client.notes = [note(1, "apple"), note(2, "banana")]
    client.batch_size = 1
    result = export_deck_vocabulary(
        ["Main", "Main::Child"], " English ", output_dir=tmp_path, client=client
    )
    assert result.total_notes == 2  # overlapping decks do not double-count notes
    assert load_words(tmp_path / "en_deck_words.txt") == ["apple", "banana"]
    assert client.queries == ['deck:"Main"', 'deck:"Main::Child"']
    client.notes = [note(2, "pear")]
    export_deck_vocabulary("Main", "en", output_dir=tmp_path, client=client)
    assert load_words(tmp_path / "en_deck_words.txt") == ["pear"]
    client.notes = []
    export_deck_vocabulary("Main", "en", output_dir=tmp_path, client=client)
    assert load_words(tmp_path / "en_deck_words.txt") == []
    assert client.tags == client.created == client.decks == []


def test_missing_field_preserves_previous_inventory(client, tmp_path, monkeypatch):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    client.notes = [note(1, "hello")]
    path = tmp_path / "en_deck_words.txt"
    save_words(["previous"], path)
    with pytest.raises(ValueError, match="Note 1 has no field 'Expression'"):
        export_deck_vocabulary(
            "test", "en", field="Expression", output_dir=tmp_path, client=client
        )
    assert load_words(path) == ["previous"]
    assert deck_vocabulary(client.notes, DummyTokenizer(), "Back").empty_notes == 1


def test_frequency_order_limits_and_exact_missing_words():
    words = frequency_vocabulary(
        ["banana", "apple", "BANANA", "", "pear 123", "art"], DummyTokenizer()
    )
    assert words == ["banana", "apple", "pear", "art"]
    assert frequency_vocabulary(words, DummyTokenizer(), limit=2) == ["banana", "apple"]
    result = find_missing_words(["apple", "apple", "cart", "rare"], words)
    assert result.deck_words == 3
    assert result.frequent_words == 4
    assert result.covered_words == 1
    assert result.missing_words == ["banana", "pear", "art"]  # art != cart
    assert result.coverage_percent == 25
    top = find_missing_words(["apple"], ["banana", "banana", "apple", "pear"], limit=2)
    assert top.frequent_words == 2
    assert top.missing_words == ["banana"]


@pytest.mark.parametrize(
    ("contents", "kwargs"),
    [
        ("\ufeff# comment\n\nbanana\napple\nBANANA\npear\n", {}),
        (
            "rank word count\n1 banana 300\n2 apple 200\n3 pear 100\n",
            {"word_column": 2, "skip_lines": 1},
        ),
        (
            "banana\t300\ttranslation\napple\t200\ttranslation\npear\t100\tx\n",
            {"word_column": 1, "delimiter": "\t"},
        ),
        (
            '"banana",300\n"apple",200\n"pear",100\n',
            {"word_column": 1, "delimiter": ","},
        ),
    ],
)
def test_frequency_file_formats(tmp_path, monkeypatch, contents, kwargs):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    source = tmp_path / "download.txt"
    source.write_text(contents, encoding="utf-8")
    words = import_frequency_vocabulary(source, "en", output_dir=tmp_path, **kwargs)
    assert words == ["banana", "apple", "pear"]
    assert load_words(tmp_path / "en_frequent_words.txt") == words


def test_malformed_column_preserves_previous_list(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    source = tmp_path / "download.txt"
    source.write_text("1 apple\ninvalid\n")
    output = tmp_path / "en_frequent_words.txt"
    save_words(["previous"], output)
    with pytest.raises(ValueError, match=r"download.txt:2: expected word column 2"):
        import_frequency_vocabulary(source, "en", output_dir=tmp_path, word_column=2)
    assert load_words(output) == ["previous"]


@pytest.mark.parametrize("kind", ["deck", "frequent", "missing"])
def test_frequency_source_cannot_be_a_workflow_output(tmp_path, kind):
    source = tmp_path / f"en_{kind}_words.txt"
    save_words(["previous"], source)
    with pytest.raises(ValueError, match="source must differ"):
        import_frequency_vocabulary(source, "en", output_dir=tmp_path)
    assert load_words(source) == ["previous"]


def test_saved_comparison_is_offline_and_language_isolated(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Comparison must not connect to Anki or load NLP")

    monkeypatch.setattr("anki_insights.vocabulary.AnkiClient", forbidden)
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer", forbidden
    )
    save_words(["saya", "makan"], tmp_path / "id_deck_words.txt")
    save_words(["saya", "dua", "makan", "nasi"], tmp_path / "id_frequent_words.txt")
    save_words(["untouched"], tmp_path / "en_missing_words.txt")
    result = export_missing_words("Indonesian", output_dir=tmp_path)
    assert result.missing_words == ["dua", "nasi"]
    assert result.coverage_percent == 50
    assert load_words(tmp_path / "id_missing_words.txt") == ["dua", "nasi"]
    assert load_words(tmp_path / "en_missing_words.txt") == ["untouched"]
    save_words(["saya", "dua", "makan", "nasi"], tmp_path / "id_deck_words.txt")
    assert export_missing_words("id", output_dir=tmp_path).missing_words == []
    assert (tmp_path / "id_missing_words.txt").read_text() == ""


def test_empty_lists_do_not_claim_full_coverage():
    assert find_missing_words([], []).coverage_percent is None
    assert find_missing_words([], ["apple"]).coverage_percent == 0
    assert find_missing_words(["apple"], ["apple"]).coverage_percent == 100


def test_missing_input_does_not_replace_missing_words(tmp_path):
    path = tmp_path / "en_missing_words.txt"
    save_words(["previous"], path)
    with pytest.raises(FileNotFoundError):
        export_missing_words("en", output_dir=tmp_path)
    assert load_words(path) == ["previous"]


def test_failed_list_write_is_atomic(tmp_path):
    path = tmp_path / "words.txt"
    save_words(["previous"], path)

    def interrupted():
        yield "partial"
        raise OSError("interrupted")

    with pytest.raises(OSError, match="interrupted"):
        save_words(interrupted(), path)
    assert load_words(path) == ["previous"]
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    ("language", "sentence", "entries", "missing"),
    [
        (
            "en",
            "The dogs eat one apple and two pears.",
            ["the", "dogs", "one", "two", "dog", "banana"],
            ["dog", "banana"],
        ),
        (
            "id",
            "Saya makan dua apel dan tiga pisang.",
            ["saya", "dua", "tiga", "makan", "minum", "nasi"],
            ["minum", "nasi"],
        ),
    ],
)
def test_spacy_coverage_keeps_number_words_and_surface_forms(
    monkeypatch, language, sentence, entries, missing
):
    spacy = pytest.importorskip("spacy")

    def forbidden(*args, **kwargs):
        raise AssertionError("Coverage must be independent of installed models")

    monkeypatch.setattr(spacy, "load", forbidden)
    tokenizer = build_vocabulary_tokenizer(language)
    deck = deck_vocabulary(
        [note(1, sentence + " 123 3.14 ! 😀 https://example.com hello@example.com")],
        tokenizer,
    )
    frequent = frequency_vocabulary(entries, tokenizer)
    assert find_missing_words(deck.words, frequent).missing_words == missing
    assert not {"123", "3.14", "https://example.com", "hello@example.com"} & set(
        deck.words
    )


def test_spacy_apostrophes_and_unicode_match():
    pytest.importorskip("spacy")
    tokenizer = build_vocabulary_tokenizer("en")
    deck = deck_vocabulary([note(1, "I don’t like CAFE\u0301.")], tokenizer)
    frequent = frequency_vocabulary(["don't", "café"], tokenizer)
    assert find_missing_words(deck.words, frequent).missing_words == []


def test_mandarin_segmentation_and_script_normalization():
    pytest.importorskip("jieba")
    pytest.importorskip("opencc")
    tokenizer = build_vocabulary_tokenizer("mandarin")
    deck = deck_vocabulary([note(1, "我喜歡學習中文。你好世界你好！123")], tokenizer)
    frequent = frequency_vocabulary(["中文", "学习", "喜欢", "世界", "苹果"], tokenizer)
    assert find_missing_words(deck.words, frequent).missing_words == ["苹果"]
    assert "123" not in deck.words


def test_deck_vocabulary_uses_bounded_batches():
    class Batched(DummyTokenizer):
        def __init__(self):
            self.sizes = []

        def tokenize(self, text):
            raise AssertionError("Should use batch tokenization")

        def tokenize_many(self, texts):
            texts = list(texts)
            self.sizes.append(len(texts))
            return [set(text.split()) for text in texts]

    tokenizer = Batched()
    result = deck_vocabulary((note(i, "hello world") for i in range(300)), tokenizer)
    assert result.words == ["hello", "world"]
    assert result.total_notes == 300
    assert tokenizer.sizes == [256, 44]


@pytest.mark.parametrize("batch", [False, True])
def test_surface_dedup_and_inventory_share_canonical_tokens(batch):
    from anki_insights import dedup_texts
    from anki_insights.tokenization import SurfaceTokenizer

    class CaseSensitiveTokenizer:
        def tokenize(self, text):
            return set(text.split())

    class BatchTokenizer(CaseSensitiveTokenizer):
        def tokenize_many(self, texts):
            return (self.tokenize(text) for text in texts)

    tokenizer = BatchTokenizer() if batch else CaseSensitiveTokenizer()
    texts = [
        "<b>APPLE</b><br>CAFE\u0301 don’t {{c1::pear::secret}}",
        "apple café don't pear",
        "&lt;pear&gt;",
        "&amp;lt;pear&amp;gt;",
    ]
    vocabulary = deck_vocabulary(
        (note(i, text) for i, text in enumerate(texts)), tokenizer
    )
    result = dedup_texts(texts, SurfaceTokenizer(tokenizer))
    expected = {"apple", "café", "don't", "pear", "<pear>", "&lt;pear&gt;"}
    assert set(vocabulary.words) == result.seen_tokens == expected
    assert result.keep_ids == [1, 3, 4]
    assert result.duplicate_ids == [2]
    assert set(frequency_vocabulary(texts, tokenizer)) == expected


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_invalid_limits(limit):
    with pytest.raises(ValueError, match="positive integer"):
        frequency_vocabulary([], DummyTokenizer(), limit=limit)
    with pytest.raises(ValueError, match="positive integer"):
        find_missing_words([], [], limit=limit)


@pytest.mark.parametrize(
    ("front", "expected"),
    [
        ("{{c1::outer {{c2::inner::secret}} word::hint}}", ["inner", "outer", "word"]),
        ('{{c1::<span title="a::b">apple</span>::hint}}', ["apple"]),
        ("{{c1::apple::hint {{c2::hidden::secret}}}}", ["apple"]),
        ("{{c1::hel}}lo {{c2::world}}", ["hello", "world"]),
        (
            "before {{c1::outer {{c2::inner}}}} after",
            ["after", "before", "inner", "outer"],
        ),
    ],
)
def test_cloze_vocabulary_preserves_bodies_and_excludes_nested_hints(front, expected):
    assert deck_vocabulary([note(1, front)], DummyTokenizer()).words == expected


def test_media_separates_visible_words():
    result = deck_vocabulary(
        [
            note(
                1, 'apple<img src="image.jpg">banana<audio src="sound.mp3"></audio>pear'
            )
        ],
        DummyTokenizer(),
    )
    assert result.words == ["apple", "banana", "pear"]


@pytest.mark.parametrize(
    ("contents", "expected"),
    [
        ('apple,"first\nsecond",30\nbanana,translation,20\n', ["apple", "banana"]),
        ('"apple\npear",30\nbanana,20\n', ["apple", "pear", "banana"]),
        (
            '# comment,"unfinished\n\napple,"first\n# second",30\nbanana,x,20\n',
            ["apple", "banana"],
        ),
    ],
)
def test_multiline_csv_records_do_not_leak_other_columns(
    tmp_path, monkeypatch, contents, expected
):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    source = tmp_path / "download.csv"
    source.write_text(contents)
    assert (
        import_frequency_vocabulary(
            source, "en", output_dir=tmp_path, word_column=1, delimiter=","
        )
        == expected
    )


@pytest.mark.parametrize("contents", ['"apple,30\nbanana,20\n', '"apple"invalid,30\n'])
def test_malformed_csv_preserves_previous_inventory(tmp_path, monkeypatch, contents):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    source = tmp_path / "download.csv"
    source.write_text(contents)
    path = tmp_path / "en_frequent_words.txt"
    save_words(["previous"], path)
    with pytest.raises(ValueError, match="download.csv:1: invalid delimited row"):
        import_frequency_vocabulary(
            source, "en", output_dir=tmp_path, word_column=1, delimiter=","
        )
    assert load_words(path) == ["previous"]


def test_limits_do_not_consume_entries_beyond_requested_distinct_words():
    def entries():
        yield "apple"
        yield "apple"
        yield "pear"
        raise AssertionError("Read beyond requested limit")

    assert frequency_vocabulary(entries(), DummyTokenizer(), limit=2) == [
        "apple",
        "pear",
    ]
    assert find_missing_words(["apple"], entries(), limit=2).missing_words == ["pear"]


def test_frequency_limit_stops_before_malformed_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    source = tmp_path / "download.csv"
    source.write_text('apple,30\n"unfinished\n')
    assert import_frequency_vocabulary(
        source, "en", output_dir=tmp_path, word_column=1, delimiter=",", limit=1
    ) == ["apple"]


def test_live_export_unions_distinct_decks_with_only_read_requests(
    tmp_path, monkeypatch
):
    from anki_insights import AnkiClient

    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    client = AnkiClient(batch_size=1)
    invoke = Mock(
        side_effect=[
            [10, 20],
            [20, 30],
            [note(10, "apple")],
            [note(20, "pear")],
            [note(30, "banana")],
        ]
    )
    monkeypatch.setattr(client, "_invoke", invoke)
    result = export_deck_vocabulary(
        ["English", "English extra"], "en", client=client, output_dir=tmp_path
    )
    assert result.total_notes == 3
    assert result.words == ["apple", "banana", "pear"]
    assert [call.args[0] for call in invoke.call_args_list] == [
        "findNotes",
        "findNotes",
        "notesInfo",
        "notesInfo",
        "notesInfo",
    ]
    assert [call.kwargs["notes"] for call in invoke.call_args_list[2:]] == [
        [10],
        [20],
        [30],
    ]


def test_failed_fetch_cannot_replace_previous_inventory(tmp_path, monkeypatch):
    from anki_insights import AnkiClient, AnkiClientError

    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer",
        lambda language: DummyTokenizer(),
    )
    client = AnkiClient(batch_size=1)
    monkeypatch.setattr(
        client,
        "_invoke",
        Mock(
            side_effect=[[1, 2], [note(1, "partial")], AnkiClientError("disconnected")]
        ),
    )
    path = tmp_path / "en_deck_words.txt"
    save_words(["previous"], path)
    with pytest.raises(AnkiClientError, match="disconnected"):
        export_deck_vocabulary("English", "en", client=client, output_dir=tmp_path)
    assert load_words(path) == ["previous"]


def test_file_limits_count_distinct_words_and_validate_before_io(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("\napple\napple\npear\nbanana\n")
    assert load_words(path, limit=2) == ["apple", "pear"]
    with pytest.raises(ValueError, match="positive integer"):
        load_words(tmp_path / "nonexistent.txt", limit=0)
    with pytest.raises(ValueError, match="positive integer"):
        export_missing_words("en", output_dir=tmp_path, limit=0)


def test_export_rejects_empty_field_before_loading_nlp_or_contacting_anki(
    tmp_path, monkeypatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError(
            "Invalid input must fail before loading NLP or contacting Anki"
        )

    monkeypatch.setattr(
        "anki_insights.vocabulary.build_vocabulary_tokenizer", forbidden
    )
    monkeypatch.setattr("anki_insights.vocabulary.AnkiClient", forbidden)
    with pytest.raises(ValueError, match="field must not be empty"):
        export_deck_vocabulary("test", "en", output_dir=tmp_path, field=" ")
