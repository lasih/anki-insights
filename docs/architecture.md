# Development

```bash
pip install -e '.[nlp,testing]'
python -m spacy download en_core_web_sm
ruff check .
ruff format --check .
mypy src/anki_insights
pytest --cov=anki_insights
python -m build
```

Tests use fake Anki clients and temporary files. NLP integration tests run when
the optional libraries/models are installed. CI tests base, NLP, and warehouse
installations. Install `.[warehouse,testing]` to run the real DuckDB/dbt integration
tests in `tests/warehouse/`; they create isolated synthetic exports and
databases. See [the warehouse guide](warehouse.md) for the export contract and views.

## Boundaries

| Modules | Responsibility |
| --- | --- |
| `cli`, `__init__` | Commands and public API |
| `anki`, `notes` | AnkiConnect transport and note fields |
| `languages`, `paths` | Language registry and output defaults |
| `text`, `tokenizers`, `normalization`, `tokenization` | Text cleanup, lazy NLP, shared batch analysis |
| `inventory`, `vocabulary` | Lexical evidence, offline comparison, file/deck workflows |
| `deduplicate`, `frequency`, `prune`, `invert` | Selection and note operations |
| `storage`, `iterables` | Atomic files, word lists, bounded iteration |
| `warehouse/bronze`, `warehouse/normalization`, `warehouse/quality`, `dbt/` | Medallion ingestion, normalized hanzi/tag matching, dbt checks, and verified Anki issue tags |

The CLI calls the public operations. NLP imports occur only when needed; saved
inventory comparisons need neither models nor Anki. Default dedup keeps its
language-specific token rules with visible HTML boundaries. Explicit surface
dedup and vocabulary inventories share text cleanup and word normalization;
lemma workflows share one versioned normalization profile.

Inventory checksums reject stale evidence, and profiles reject incompatible
analyses, including obsolete built-in profiles in offline comparisons.
Full-deck dedup starts with fresh coverage; its optional token snapshot is output
only. Frequency selection independently compares coverage before and after
selection before writing reports or tags. Individual output files are replaced
atomically; interrupted multi-file refreshes may require regeneration.

Preserve public imports, command options, report formats, and explicit paths.
Normalization changes need behavioral regression tests and a profile-version bump
when stored evidence becomes incompatible. `pyproject.toml` owns dependencies and
tooling. Package builds exclude `data/`; generated outputs stay out of Git.
