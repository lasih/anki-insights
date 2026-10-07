# Architecture

This document describes the current implementation. The [project vision](vision.md)
sets out the proposed design for user-defined worlds and reusable workflows.

Two independent Python distributions share this repository:

```text
src/anki_insights/           generic Anki library and CLI
warehouse/
  pyproject.toml            warehouse dependencies and CLI
  src/anki_warehouse/       ingestion, language sync workflows, quality checks
  dbt/
    models/bronze/          raw notes
    models/silver/          normalized notes and language views
    models/gold/            translations, issues, tag actions
    tests/gold/             issue-producing data tests
tests/                      library tests
tests/warehouse/            warehouse integration tests
data/                       source files and ignored generated outputs
```

`anki-warehouse` depends on `anki-insights`. The library never imports the warehouse.
Its wheel has no dbt models, three-deck schema, or warehouse dependencies. Warehouse
commands currently run from this repository with `warehouse/dbt` as the project path;
`--project-dir` supports another dbt checkout.

| Library module | Responsibility |
| --- | --- |
| `anki`, `notes` | AnkiConnect transport and typed fields |
| `languages`, `tokenizers` | Three language adapters with case-insensitive word forms |
| `pinyin` | Optional numbered pronunciation from the shared Jieba segments |
| `text`, `tokenization` | Anki markup extraction and bounded ordered batches |
| `deduplicate` | Greedy vocabulary coverage and duplicate-tag refresh |
| `vocabulary`, `frequency` | Plain word lists, missing words, frequency selection |
| `prune`, `invert` | Word-count flags and backed-up note inversion |
| `storage`, `paths`, `iterables` | Atomic output and small shared helpers |
| `cli` | CLI adapters |

Optional NLP imports occur when their tokenizers are constructed. Indonesian works
with the base installation; English needs spaCy and Mandarin needs Jieba. No trained
models, stemming, or script-conversion packages are used for vocabulary matching.
The optional `pinyin` extra adds pypinyin and its phrase dictionary; the warehouse
installs it automatically. Strict `中文`/`Lang` schemas and three-way writeback remain
warehouse responsibilities, alongside the independent `Lang::Indonesian` inversion
workflow.

Library word matching ignores case but preserves word forms and Unicode spelling.
Warehouse hanzi normalization serves a separate purpose: matching translations despite
HTML, punctuation, whitespace, and invisible characters. See the
[warehouse contract and lineage](../warehouse/README.md).

## Indonesian inversion workflow

`anki-warehouse sync-indonesian` reads source notes from the exact `🇮🇩` parent
and English targets from `🇮🇩::🇦🇺` and its descendants. Both use
`Lang::Indonesian` with exactly `Front`, `Back`, and `Sequence`. It reuses the
library's Indonesian tokenizer and vocabulary deduplicator, ranks sources with
the expected type and fields by creation order, and plans Front/Back inversion
with the same Sequence. A vocabulary duplicate alone does not prevent inversion.

Sequence is the machine-maintained business key. The planner binds existing
source/English numbers before allocating new numbers in creation order. A deletion
therefore moves surviving pairs together without transferring the orphan's history.
Identical text with different keys remains separate. When a side has no usable
number, a unique reversed field pair can initialize the match after visible-text
extraction, Unicode NFC normalization, and whitespace collapse. Normal matching
uses Sequence; source-note link tags are removed.

Shared working Sequence values identify pairs before content updates or creation.
A local, temporary Sequence journal records in-progress moves using note IDs as
write handles. Retries complete those moves before matching numbers again; creation
timeouts can be reconciled through the working Sequence. The journal is cleared
after verified writes. Deleted sources clear their surviving target's key during
recovery. A dry run projects recovery without applying it.

Quality diagnostics are evaluated for all notes, and unsafe groups are skipped
while independent groups synchronize. Duplicate or ambiguous keys retain their
numbers for review; other groups avoid those occupied numbers. Wrong-type or
wrong-schema notes receive tags without field changes. Missing source text keeps
the target's Front/Back while allowing a known pair's numbers to move together.

The workflow backs up the source/target snapshot and plan, checks freshness before
writing, journals creation and numbering changes, and verifies the final state. It preserves
target user tags and review history while mirroring `token_duplicate`. Orphan
targets retain content, lose stale Sequence when their schema permits, and receive
a workflow-specific quality tag. Known quality tags are recomputed on each run;
user tags and unknown quality tags are preserved. Content diagnostics and orphans
return exit code 0 with issue and skipped-source counts, while transport,
configuration, freshness, and verification failures remain fatal.
Its artifacts live under `data/shared/backups/indonesian_sync_*/`;
it neither writes the Chinese bronze/database nor invokes dbt. The existing
Chinese Indonesian deck `🇨🇳::🇮🇩` remains a separate `Lang` translation deck
matched by Hanzi.

## Development checks

```bash
pip install -e '.[nlp,testing,integration]' -e ./warehouse
ruff check .
ruff format --check .
mypy src/anki_insights warehouse/src/anki_warehouse
pytest -q
python -m build
python -m build ./warehouse
```

For base-package checks without NLP or dbt, run `pytest --ignore=tests/warehouse`;
optional tokenizer integration tests skip when dependencies are absent.

The optional `integration` extra pins Anki 25.9.2 for tests against temporary
collections. These tests verify literal deck searches and preservation of card
IDs, due dates, intervals, review history, and stored FSRS/custom data when the
client updates fields/tags or appends Sequence. CI runs them in the warehouse job.
They do not open or modify the user's live Anki collection, and Anki is not a
runtime dependency of either CLI.
