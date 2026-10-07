# Architecture

Two independent Python distributions share this repository:

```text
src/anki_insights/           generic Anki library and CLI
warehouse/
  pyproject.toml            warehouse dependencies and CLI
  src/anki_warehouse/       ingestion, Hanzi-anchored sync, quality checks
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
warehouse responsibilities.

Library word matching ignores case but preserves word forms and Unicode spelling.
Warehouse hanzi normalization serves a separate purpose: matching translations despite
HTML, punctuation, whitespace, and invisible characters. See the
[warehouse contract and lineage](../warehouse/README.md).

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
