"""Public package exports for anki_insights.

Only the domain and integration surface is imported here; the ``cli``
subpackage keeps typer isolated from library users.
"""

from anki_insights.anki import (
    AnkiBatchError,
    AnkiClient,
    AnkiClientError,
    AnkiTransportError,
)
from anki_insights.core import (
    AnalysisResult,
    CardLengthFilter,
    DedupConfig,
    DeduplicationStream,
    Deduplicator,
    DedupSummary,
    InvertConfig,
    Inverter,
    PruneCandidate,
    PruneConfig,
    PruneResult,
    ReportRow,
    dedup_texts,
    dedup_to_csv,
    export_csv,
    prune_long_cards,
    run_deduplication,
    stream_deduplication,
)
from anki_insights.core.collection import (
    iter_notes,
    load_notes,
    snapshot_notes,
    validated_notes,
)
from anki_insights.core.html_utils import normalize_whitespace, strip_html
from anki_insights.core.models import AnkiField, AnkiNote
from anki_insights.tokenizers import (
    IndonesianTokenizer,
    JapaneseTokenizer,
    MandarinTokenizer,
    SpacyTokenizer,
    Tokenizer,
    VietnameseTokenizer,
    build_tokenizer,
)

__version__ = "2.0.0"

__all__ = [
    "AnalysisResult",
    "AnkiBatchError",
    "AnkiClient",
    "AnkiClientError",
    "AnkiField",
    "AnkiNote",
    "AnkiTransportError",
    "CardLengthFilter",
    "DedupConfig",
    "DedupSummary",
    "DeduplicationStream",
    "Deduplicator",
    "IndonesianTokenizer",
    "InvertConfig",
    "Inverter",
    "JapaneseTokenizer",
    "MandarinTokenizer",
    "PruneCandidate",
    "PruneConfig",
    "PruneResult",
    "ReportRow",
    "SpacyTokenizer",
    "Tokenizer",
    "VietnameseTokenizer",
    "build_tokenizer",
    "dedup_texts",
    "dedup_to_csv",
    "export_csv",
    "iter_notes",
    "load_notes",
    "normalize_whitespace",
    "prune_long_cards",
    "run_deduplication",
    "snapshot_notes",
    "stream_deduplication",
    "strip_html",
    "validated_notes",
]
