"""Core domain logic: deduplication, inversion, and pruning.

The core package is transport-agnostic: I/O boundaries are declared in
``ports`` and satisfied by ``anki_insights.anki`` adapters.
"""

from anki_insights.core.deduplicate import (
    AnalysisResult,
    DedupConfig,
    DeduplicationStream,
    Deduplicator,
    DedupSummary,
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
    "CardLengthFilter",
    "DedupConfig",
    "DedupSummary",
    "DeduplicationStream",
    "Deduplicator",
    "InvertConfig",
    "Inverter",
    "PruneCandidate",
    "PruneConfig",
    "PruneResult",
    "ReportRow",
    "dedup_texts",
    "dedup_to_csv",
    "export_csv",
    "prune_long_cards",
    "run_deduplication",
    "stream_deduplication",
]
