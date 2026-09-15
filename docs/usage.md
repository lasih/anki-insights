# Commands and files

Follow the [README workflow](../README.md) to import targets, measure coverage,
and preview compaction. Commands reading Anki include subdecks and all card states,
including suspended cards. Tags apply to notes, which may have multiple cards.
Deck names are literal: `*` and `_` in a name do not select other decks.

## Commands

| Command | Result |
| --- | --- |
| `frequency-vocabulary FILE --language id --normalization lemma` | Import frequency entries in source order |
| `deck-vocabulary --deck NAME --language id --normalization lemma` | Export deck words; repeat `--deck` to combine decks |
| `missing-words --language id --normalization lemma` | Compare saved inventories offline |
| `frequency-dedup --deck NAME --language id --dry-run` | Preview a subset preserving every covered frequency entry |
| `dedup --deck NAME --language id --normalization lemma --no-tag-duplicates` | Preview redundancy across all vocabulary |
| `no-frequency-found --deck NAME --language id --dry-run` | Find sentences without eligible frequent words |
| `less-than-words 5 --deck NAME --language id --dry-run` | Find sentences with fewer than five words |
| `over-words 12 --deck NAME --language id --dry-run` | Find sentences with more than twelve words |
| `invert --source-deck NAME --target-deck REVERSED` | Back up and create notes with Front/Back swapped |

Prefix commands with `anki-insights`. Append `--help` for all options.
Use `--field` for a sentence field other than `Front`, and `--anki-url` for another
AnkiConnect address. Inversion uses `--front-field`, `--back-field`, and
`--model-name` (default `Basic`). It creates notes immediately and has no dry run.

## Matching and tags

Use the same normalization mode for frequency import, deck export, and comparison.
`surface` is the default; `lemma` also matches supported grammatical forms.
In lemma coverage, `exact` and `lemma` count as covered; `related` and `missing`
remain in the missing list. Related roots alone never establish coverage.

Indonesian analysis preserves derivational forms and lexical exceptions. Voice
and clitic matches require supporting dictionary evidence; a conflicting
whole-word root prevents a guessed suffix split from establishing coverage.
This also applies inside combined endings such as `-kulah`: `memangkulah`
can represent `pangku`, but cannot represent `memang`. Ambiguous dictionary
entries remain distinct, so some valid grammatical forms may still appear as
missing and need review.

`frequency-dedup` requires a lemma frequency inventory. Each final keeper uniquely
covers at least one entry; the selection need not be the smallest possible deck.
The report lists matched, newly contributed, and essential frequency entries.
Indonesian particles are deprioritized initially but retained when needed for full
coverage. `--ignore-word WORD` and `--no-default-ignores` change that priority.

Omit the preview flag to apply these tags:

| Command | Tag behavior |
| --- | --- |
| `frequency-dedup` | Refreshes `frequency_duplicate` on removal candidates |
| Lemma `dedup` | Refreshes `lemma_duplicate` and `lemma_review`; new forms or grammar require review |
| Default/surface `dedup` | Adds `token_duplicate` |
| `no-frequency-found` | Adds `no_frequency_found`; uses default dedup tokenization |
| Word-count commands | Add `less_than_N_words` or `over_N_words`; repeats count, thresholds are strict |
| `invert` | Marks sources `copied_source` and copies `copied_inverted`; skips copied sources and blank sides |

Additive tags are not cleared when sentences change. Use the freshly refreshed
`frequency_duplicate` tag for frequency compaction; other analyses select different
candidates. Refresh the deck inventory and comparison after moving or editing notes.

Default/surface `dedup --cache-path FILE` writes a JSON snapshot of the current
deck's observed tokens. It never reads that file as prior coverage: previews,
reruns, and changed decks are always analyzed from scratch. Explicit surface
dedup shares vocabulary export's case, Unicode, apostrophe, and cloze rules.
HTML blocks and line breaks separate words in default dedup and frequency flags.

## Input and output

Frequency sources must be UTF-8 and already ordered by frequency. Blank lines and
`#` comments are skipped. For ranks/counts/translations, select only the word column:

```bash
anki-insights frequency-vocabulary words.tsv --language id --normalization lemma --word-column 2 --delimiter tab --skip-lines 1 --limit 3000
```

Columns start at 1. Delimiters accept `tab`, `comma`, `space`, or one character;
omit for whitespace splitting. `--limit` counts distinct normalized entries.
Keep the original source separate from generated inventories.

Defaults are relative to the working directory:

| Location | Contents |
| --- | --- |
| `data/<language>/vocabulary/` | `<code>_deck_words.txt`, `<code>_frequent_words.txt`, and lemma `.analysis.json` evidence |
| Same folder after comparison | `<code>_missing_words.txt`; lemma mode also writes `_missing_lemmas.txt`, `_related_words.txt`, and `_coverage.csv` |
| `data/<language>/reports/` | Selection and dedup CSVs |
| `data/shared/backups/` | Inversion snapshots and progress journals |

Use `--output-dir` consistently across vocabulary commands. On `frequency-dedup`
it selects the inventory folder; `--report-path` sets the report file. On `dedup`
it selects the report folder. Inversion accepts `--backup-root`.
Outputs are replaced on reruns; inventory refreshes clear derived comparison files.
Copy reports elsewhere to retain history or compare decks.

| Code | Language folder | Additional lemma model |
| --- | --- | --- |
| `en` | `english` | `en_core_web_sm` |
| `id` | `indonesian` | — |
| `zh` | `mandarin` | — |
| `fr` | `french` | `fr_core_news_sm` |
| `es` | `spanish` | `es_core_news_sm` |
| `ja` | `japanese` | — |
| `vi` | `vietnamese` | — |

Install a listed model with `python -m spacy download MODEL`.
If analysis is missing, stale, or incompatible after an NLP update, regenerate
both inventories with `--normalization lemma`. A coverage-verification failure
stops frequency selection before reports or tags are written. After a partial tag
failure, reconnect and rerun the tagging command. Inversion journals record created
IDs for recovery; check them before retrying an interrupted copy.

The corrected normalization profile is `conservative-lemma-v4`. Inventories made
with earlier built-in profiles are rejected even when both saved profiles match.
After upgrading, rerun `frequency-vocabulary` and `deck-vocabulary` with
`--normalization lemma`, then rerun `missing-words` and preview `frequency-dedup`.

## Python

The [public API](../src/anki_insights/__init__.py) exposes the same operations:

```python
from anki_insights import run_frequency_selection

selection = run_frequency_selection("🇮🇩", "id", dry_run=True)
assert selection.covered_words_before == selection.covered_words
```

Live operations accept `client=`. For offline work, use `deck_vocabulary`,
`dedup_texts`, `dedup_lemmas`, `compare_inventories`, or `select_frequency_sentences`.
