# anki-insights

Small Python library and CLI for Anki vocabulary, deduplication, and note utilities.
Supports **English, Indonesian, and Mandarin**. Deck names and fields are configurable.

| Language | Tokenization |
| --- | --- |
| English (`en`) | Blank spaCy English tokenizer; no trained model |
| Indonesian (`id`) | Whole words; no NLP dependency |
| Mandarin (`zh`) | Jieba word segmentation |

Matching ignores case and preserves word forms. It does not stem, merge grammatical
forms, normalize Unicode, or convert simplified/traditional characters. Anki HTML,
media references, cloze labels/hints, punctuation-only tokens, and numeric-only tokens
are excluded. Internal Indonesian hyphens and apostrophes stay part of the word.

## Install

Python 3.11 or later:

```bash
pip install -e '.[nlp]'
anki-insights --help
```

Use `pip install -e .` for Indonesian-only use. No language model download is needed.
Live commands require Anki with AnkiConnect running at `http://localhost:8765`.

## Deduplicate

```bash
anki-insights dedup --language zh --deck '🇨🇳::🇨🇳' --no-tag-duplicates
anki-insights dedup --language zh --deck '🇨🇳::🇨🇳'
```

Each note is kept if it adds a word not covered by earlier notes. Other notes get
`token_duplicate`; resolved flags are removed on rerun. Order matters. This selects
vocabulary coverage, not sentence meaning, and does not delete notes. Reports go to
`data/<language>/reports/` by default.

## Vocabulary and frequency coverage

```bash
anki-insights frequency-vocabulary data/indonesian/sources/frequent_words.txt --language id
anki-insights deck-vocabulary --deck '🇨🇳::🇮🇩' --language id
anki-insights missing-words --language id
anki-insights frequency-dedup --deck '🇨🇳::🇮🇩' --language id --dry-run
```

These commands share the deduplication tokenizer. See [usage](docs/usage.md) for
file formats, commands, and the Python API; [architecture](docs/architecture.md)
explains the package boundary.

## Three-deck warehouse

The separate [warehouse application](warehouse/README.md) discovers flag-named
Anki subdecks under the Chinese superdeck (`🇨🇳::🇨🇳`, `🇨🇳::🇦🇺`, and
`🇨🇳::🇮🇩`) and synchronizes three languages around normalized hanzi. Mandarin uses
`中文`; English and Indonesian use `Lang`. It regenerates numbered spoken-tone pinyin,
creates missing counterparts, and keeps their fields and tags aligned with Mandarin.
A shared `Sequence` number follows Mandarin creation order and is regenerated on sync.
Sync also recomputes vocabulary duplicates and tags notes with missing fields,
even when those problems block translation creation. Errors identify the Hanzi.

```bash
pip install -e . -e ./warehouse
anki-warehouse sync --dry-run
anki-warehouse sync
```

Live snapshots go to `data/bronze/anki/live.json`; originals and change plans go to
`data/shared/backups/`. Manual exports/imports are optional. `anki-warehouse load`
only refreshes bronze; `anki-warehouse check` only audits and refreshes issue tags.

The generic `anki-insights` wheel contains no warehouse code or dbt dependencies.
The warehouse alone owns the three-deck schema, hanzi normalization, and medallion models.
