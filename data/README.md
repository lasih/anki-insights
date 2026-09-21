# Data

Original Anki exports live in `bronze/anki/`. Original vocabulary sources live in
`english/sources/`, `indonesian/sources/`, and `mandarin/sources/`.

Generated vocabulary, reports, backups, the DuckDB database, and gold outputs are
excluded from Git. The default database is `warehouse/anki.duckdb` under this folder.

Run `anki-warehouse check` from the repository root to audit live Anki and refresh
issue tags. For TXT exports, run `anki-warehouse load` then `anki-warehouse check
--offline`. See the [warehouse documentation](../warehouse/README.md).
