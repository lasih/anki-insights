"""Core domain logic: deduplication, inversion, and pruning.

The core package is transport-agnostic: I/O boundaries are declared in
``ports`` and satisfied by ``anki_insights.anki`` adapters.
"""

from anki_insights.core.deduplicate import (
    AnalysisResult,
    DedupConfig,
    DedupSummary,
    DeduplicationStream,
    Deduplicator,
    ReportRow,
    dedup_texts,
    dedup_to_csv,
    export_csv,
    run_deduplication,
    stream_deduplication,
)
from anki_insights.core.invert import InvertConfig, Inverter
from anki_insights.core.prune import (
    CardLengthFilter,
    PruneCandidate,
    PruneConfig,
    PruneResult,
    prune_long_cards,
)

__all__ = [
    "AnalysisResult",
    "DedupConfig",
    "DedupSummary",
    "Deduplicator",
    "DeduplicationStream",
    "ReportRow",
    "InvertConfig",
    "Inverter",
    "CardLengthFilter",
    "PruneCandidate",
    "PruneConfig",
    "PruneResult",
    "dedup_texts",
    "dedup_to_csv",
    "export_csv",
    "prune_long_cards",
    "run_deduplication",
    "stream_deduplication",
]