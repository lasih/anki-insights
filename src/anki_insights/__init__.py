"""Public package exports for anki_insights (src layout).

This module re-exports the high-level API for convenience.
"""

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
    IndonesianTokenizer,
    JapaneseTokenizer,
    MandarinTokenizer,
    SpacyTokenizer,
    Tokenizer,
    VietnameseTokenizer,
    build_tokenizer,
)

__all__ = [
    "count_words",
    "dedup_texts",
    "less_than_words",
    "over_words",
    "run_word_flag",
    "WordFlagResult",
    "VietnameseTokenizer",
    "build_tokenizer",
    "AnkiClient",
    "AnkiClientError",
    "DedupConfig",
    "Deduplicator",
    "AnalysisResult",
    "export_csv",
    "run_deduplication",
    "normalize_whitespace",
    "strip_html",
    "InvertConfig",
    "Inverter",
    "IndonesianTokenizer",
    "MandarinTokenizer",
    "JapaneseTokenizer",
    "SpacyTokenizer",
    "Tokenizer",
]
