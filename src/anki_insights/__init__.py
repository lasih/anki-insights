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
from .frequency import (
    FrequencySelection,
    no_frequency_found,
    run_frequency_flag,
    run_frequency_selection,
    select_frequency_sentences,
)
from .invert import InvertConfig, Inverter
from .prune import WordFlagResult, less_than_words, over_words, run_word_flag
from .text import count_words, normalize_whitespace, visible_text
from .tokenizers import (
    BatchTokenizer,
    IndonesianTokenizer,
    MandarinTokenizer,
    SpacyTokenizer,
    Tokenizer,
    build_tokenizer,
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
    "FrequencySelection",
    "select_frequency_sentences",
    "run_frequency_selection",
    "AnkiClient",
    "AnkiClientError",
    "BatchTokenizer",
    "DedupConfig",
    "Deduplicator",
    "DeckVocabulary",
    "IndonesianTokenizer",
    "InvertConfig",
    "Inverter",
    "MandarinTokenizer",
    "SpacyTokenizer",
    "Tokenizer",
    "VocabularyCoverage",
    "WordFlagResult",
    "build_tokenizer",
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
    "no_frequency_found",
    "normalize_whitespace",
    "over_words",
    "run_deduplication",
    "run_frequency_flag",
    "run_word_flag",
    "save_words",
    "visible_text",
]
