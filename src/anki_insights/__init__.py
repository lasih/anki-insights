"""Public package exports for anki_insights (src layout).

This module re-exports the high-level API for convenience.
"""

from .anki import AnkiClient, AnkiClientError
from .collection import load_notes, snapshot_notes
from .config import Profile, load_profiles
from .deduplicate import (
    AnalysisResult,
    DedupConfig,
    Deduplicator,
    dedup_texts,
    export_csv,
    run_deduplication,
)
from .html_utils import normalize_whitespace, strip_html
from .insights import DeckInsights, NoteInsight, analyze_deck
from .invert import InvertConfig, Inverter
from .planner import StudyItem, StudyPlan, plan_study
from .prune import (
    CardLengthFilter,
    PruneCandidate,
    PruneConfig,
    PruneResult,
    prune_long_cards,
)
from .reports import render_html, write_report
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
    "Profile",
    "load_profiles",
    "StudyItem",
    "StudyPlan",
    "plan_study",
    "dedup_texts",
    "build_tokenizer",
    "VietnameseTokenizer",
    "DeckInsights",
    "NoteInsight",
    "analyze_deck",
    "write_report",
    "render_html",
    "load_notes",
    "snapshot_notes",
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
    "CardLengthFilter",
    "PruneCandidate",
    "PruneConfig",
    "PruneResult",
    "prune_long_cards",
    "IndonesianTokenizer",
    "MandarinTokenizer",
    "JapaneseTokenizer",
    "SpacyTokenizer",
    "Tokenizer",
]
