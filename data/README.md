# Data layout

The three-language warehouse follows this lineage:

1. `bronze/anki/{mandarin,english,indonesian}.txt`: source exports with original tags.
2. `warehouse/anki.duckdb`: raw bronze, normalized silver, and checked gold relations.
3. `gold/quality_issues.csv` and `gold/flagged_decks/`: generated findings and tagged copies.

Run `anki-insights warehouse-check` to refresh from Anki and apply issue tags.
Run `warehouse-load` followed by `warehouse-check --offline` to audit the TXT files.
See [warehouse documentation](../docs/warehouse.md) for schemas and normalization.

The `english/`, `indonesian/`, and `mandarin/` folders contain the separate existing
frequency/vocabulary workflows. They are not sources for translation matching.
Generated databases, reports, and tagged copies are excluded from Git.
