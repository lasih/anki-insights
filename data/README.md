# Your learning files

Start with the language you want to work on. Within each language, folders describe
what the files are for:

```text
data/
  indonesian/
    sources/       Downloaded frequency lists and source sentences
    exports/       Prepared TSV files to import into Anki
    vocabulary/    Current inventories, coverage, and missing words
    reports/       Current compaction reports
      archive/     Earlier reports kept for reference
  english/
    vocabulary/
    reports/
  mandarin/
    vocabulary/
    reports/
  vietnamese/
    reports/archive/
  shared/
    backups/       Inversion snapshots and journals spanning languages
    reports/       Cross-language audits
      archive/     Historical reports with an unclear language
```

Folders are created only when needed. The same structure supports French, Spanish,
Japanese, and future files for any of the current languages.

## Everyday use

- Put original lists and sentence collections in `<language>/sources/`.
- Open `<language>/vocabulary/*_missing_lemmas.txt` to plan new sentences.
- Consult `<language>/vocabulary/*_coverage.csv` for matching evidence.
- Review `<language>/reports/` before pruning notes.
- Keep prepared Anki imports in `<language>/exports/`.
- Keep backups and original sources; computed reports can be regenerated.

The CLI selects the language directory from `--language`: `id` and `indonesian`
both use `indonesian/`; `en` uses `english/`; `zh`, `chinese`, and `mandarin` use
`mandarin/`. French, Spanish, Japanese, and Vietnamese use their full English names.
Existing language prefixes on generated filenames are retained to distinguish files
when you explicitly choose a common output directory.

Paths are relative to the directory where you run the command. `--output-dir`
selects the exact destination directory instead of the language default.
`--backup-root` overrides `data/shared/backups/`. Inversion backups stay shared
because a run can copy notes between languages and does not require language flags.

Local learning data is ignored by Git and excluded from package distributions.
This guide is the only tracked file in `data/` and is included in source distributions.

## Where your previous files went

All learning inputs, exports, reports, and backups were preserved during cleanup.

| Previous location | Current location |
| --- | --- |
| `id_frequent_words.txt` | `data/indonesian/sources/frequent_words.txt` |
| `🇮🇩.txt` | `data/indonesian/sources/sentences.txt` |
| `new_indonesian.tsv` | `data/indonesian/exports/anki_import.tsv` |
| `new_indonesian_review.tsv` | `data/indonesian/exports/anki_import_review.tsv` |
| `vocabulary/id_*` | `data/indonesian/vocabulary/id_*` |
| `vocabulary/en_*` | `data/english/vocabulary/en_*` |
| `vocabulary/zh_*` | `data/mandarin/vocabulary/zh_*` |
| Current language reports | `data/<language>/reports/` |
| Older language reports | `data/<language>/reports/archive/` |
| Cross-language audit | `data/shared/reports/language_learning_audit.md` |
| Unclassified historical report | `data/shared/reports/archive/dedup_in_report.csv` |
| `backup/` | `data/shared/backups/` |

Historical backup summaries retain the paths recorded when they were created;
their containing directories have moved as listed above.
