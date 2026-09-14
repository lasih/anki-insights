# Architecture and development

The application is a small flat Python package. Modules have explicit
responsibilities; CLI adapters call the same operations exposed by the Python API.

## Source responsibilities

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Stable public exports |
| `cli.py` | Argument parsing and command summaries |
| `anki.py` | AnkiConnect requests, response validation, and transport errors |
| `notes.py` | Note types and tolerant/strict field access |
| `iterables.py` | Bounded batching, independent of transport or NLP |
| `paths.py` | Shared default URL and local output locations |
| `text.py` | HTML, media, cloze, whitespace cleanup, and word counts |
| `tokenizers.py` | Lazy language factories and segmentation adapters |
| `normalization.py` | Shared lexical evidence and language normalization |
| `inventory.py` | Inventory persistence and pure vocabulary comparison |
| `vocabulary.py` | Frequency-file parsing and deck/file workflow orchestration |
| `deduplicate.py` | Vocabulary analysis, reports, caches, and review tags |
| `prune.py` | Word-count selection and tags |
| `invert.py` | Reversed note copies, snapshots, and journals |
| `storage.py` | Atomic local file replacement |

Shared note data and batching have no dependency on the Anki transport. Text
cleanup and inventory comparison use these shared modules directly. NLP libraries
are imported when the requested tokenizer or normalizer is constructed. Comparing
saved inventories needs neither a live Anki connection nor an NLP model.

Existing public module paths are retained. `anki.py` and `text.py` re-export their
previously available shared helpers; their implementations have a single home in
`notes.py` and `iterables.py`.

## Data flow

```mermaid
flowchart LR
    Anki[Anki target-language fields] --> Normalize[Shared normalizer]
    Source[Frequency file] --> Parse[Selected word column]
    Parse --> Normalize
    Normalize --> Inventory[Words and normalization evidence]
    Inventory --> Compare[Offline comparison]
    Compare --> Missing[Missing lemmas and matching evidence]
    Anki --> Dedup[Compaction analysis]
    Normalize --> Dedup
    Dedup --> Review[Report and optional review tags]
```

Both vocabulary sources use the same normalization profile. Reports distinguish
surface equality, lemma equality, related roots, and missing vocabulary. File
checksums detect stale evidence; profile comparison prevents mixing incompatible
normalizers. Refreshing inventories invalidates their derived coverage reports.

Compaction keeps notes introducing new lemmas, separates notes adding forms or
detected grammar for review, and marks vocabulary-redundant candidates. It does
not delete or suspend notes. Related roots never establish redundancy.

## Files and defaults

`paths.py` defines defaults shared by the CLI and Python API:

| Purpose | Default |
| --- | --- |
| AnkiConnect | `http://localhost:8765` |
| Vocabulary outputs | `data/<language>/vocabulary/` |
| Analysis reports | `data/<language>/reports/` |
| Inversion backups | `data/shared/backups/` |

Language folders use full names (`indonesian`, `english`, `mandarin`, `french`,
`spanish`, `japanese`, `vietnamese`). The resolver normalizes language aliases;
different languages receive separate default directories. Inversion backups remain
shared because those operations can span languages. Directories are created on use.

Paths are relative to the current working directory. Existing explicit
`output_dir`, `--output-dir`, `backup_root`, and `--backup-root` settings continue
to work. See the [data migration guide](../data/README.md) for relocated local files.
The code does not search for the repository root or move data automatically.

`pyproject.toml` is the dependency and tooling source of truth. Install optional
NLP and development dependencies with `pip install -e '.[nlp,testing]'`. The removed
`requirements.txt` wrapper is no longer needed.

Setuptools builds the package from `src/`. `MANIFEST.in` includes documentation and
tests and the data directory guide in source distributions and excludes local learning data. Wheels contain
the package and distribution metadata. Build products, bytecode, tool caches, and
editable-install metadata are generated and ignored by Git; they may reappear
after development commands.

## Verification

```bash
ruff check .
ruff format --check .
mypy src/anki_insights
pytest --cov=anki_insights
python -m build
```

Tests use injected Anki clients and temporary output directories. Shared test
doubles live in `tests/helpers.py`. No test requires a running Anki instance.
CI checks both a base installation and the optional NLP installation, installing
the English model for its lemma integration tests. Publication remains a separate
release workflow.

Changes to normalization must include behavioral regression tests and a profile
version update when existing inventory analyses become incompatible. Layout
changes must preserve public imports and explicit user paths. Generated data does
not belong in source control or package distributions.
