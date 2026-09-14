"""Public API for Anki note analysis and transformations."""

from .anki import AnkiClient, AnkiClientError
from .deduplicate import (
    AnalysisResult,
    DedupConfig,
    Deduplicator,
    dedup_texts,
    export_csv,
    run_deduplication,
)
from .invert import InvertConfig, Inverter
from .prune import WordFlagResult, less_than_words, over_words, run_word_flag
from .text import count_words, normalize_whitespace, strip_html
from .tokenizers import (
    BatchTokenizer,
    IndonesianTokenizer,
    JapaneseTokenizer,
    MandarinTokenizer,
    SpacyTokenizer,
    Tokenizer,
    VietnameseTokenizer,
    build_tokenizer,
    build_vocabulary_tokenizer,
)
from .vocabulary import (
    DeckVocabulary,
    VocabularyCoverage,
    deck_vocabulary,
    export_deck_vocabulary,
    export_missing_words,
    find_missing_words,
    frequency_vocabulary,
    import_frequency_vocabulary,
    load_words,
    save_words,
)

__all__ = [
    "AnalysisResult",
    "AnkiClient",
    "AnkiClientError",
    "BatchTokenizer",
    "DedupConfig",
    "Deduplicator",
    "DeckVocabulary",
    "IndonesianTokenizer",
    "InvertConfig",
    "Inverter",
    "JapaneseTokenizer",
    "MandarinTokenizer",
    "SpacyTokenizer",
    "Tokenizer",
    "VietnameseTokenizer",
    "VocabularyCoverage",
    "WordFlagResult",
    "build_tokenizer",
    "build_vocabulary_tokenizer",
    "count_words",
    "dedup_texts",
    "deck_vocabulary",
    "export_csv",
    "export_deck_vocabulary",
    "export_missing_words",
    "find_missing_words",
    "frequency_vocabulary",
    "import_frequency_vocabulary",
    "less_than_words",
    "load_words",
    "normalize_whitespace",
    "over_words",
    "run_deduplication",
    "run_word_flag",
    "save_words",
    "strip_html",
]
