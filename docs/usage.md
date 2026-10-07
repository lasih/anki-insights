# Usage

Run from the repository root for the default `data/` layout. Use `--help` on any
command for options. Language codes/names: `en`/`english`, `id`/`indonesian`,
`zh`/`mandarin` (also `cn`/`chinese`).

For the Chinese superdeck layout, pass the full language subdeck path:
`--deck '🇨🇳::🇨🇳'` for Mandarin, `--deck '🇨🇳::🇦🇺'` for English, and
`--deck '🇨🇳::🇮🇩'` for Indonesian. Each search includes further subdecks.
Searching `--deck '🇨🇳'` includes all three languages; use a language subdeck for
language-specific commands. Warehouse commands discover these paths automatically.

## Commands

| Command | Behavior |
| --- | --- |
| `dedup --deck NAME --language id` | Recompute word coverage; refresh `token_duplicate` |
| `deck-vocabulary --deck NAME --language id` | Save distinct words; repeat `--deck` to combine decks |
| `frequency-vocabulary FILE --language id` | Tokenize a frequency list, preserving first-occurrence order |
| `missing-words --language id` | Compare saved lists offline |
| `frequency-dedup --deck NAME --language id` | Refresh `frequency_duplicate` while preserving covered frequency words |
| `no-frequency-found --deck NAME --language id` | Refresh `no_frequency_found` for notes matching no frequency words |
| `less-than-words 3 --deck NAME --language id` | Add `less_than_3_words` to matching notes |
| `over-words 12 --deck NAME --language id` | Add `over_12_words` to matching notes |
| `invert --source-deck SOURCE --target-deck TARGET` | Back up and copy notes with front/back exchanged |
| `version` | Print the installed package version |

`dedup` requires an explicit `--deck`. Preview it with `--no-tag-duplicates`. Preview frequency and word-count tagging
with `--dry-run`. Vocabulary commands never change Anki. Word-count flags are
additive; duplicate and no-frequency flags clear when resolved. `invert` creates
notes and writes a backup first. All commands accept configurable deck/field paths;
use `--anki-url` to override the server address where available.

Deduplication is greedy in the order returned by AnkiConnect. Notes without usable
words add no vocabulary. English uses spaCy token boundaries (including its standard
contraction splitting), Indonesian uses whole words, and Mandarin uses Jieba.
Only case is ignored: `baca`, `membaca`, and `bacaan` are distinct, as are `dog` and
`dogs`. No stop-word list excludes connectors or particles.

Frequency selection may discard an earlier keeper if later keepers cover all its
frequency words. Every retained note uniquely contributes at least one frequency
word. Before writing tags, the command verifies coverage before and after selection.
This does not guarantee the smallest possible subset or preserve sentence meanings.

## Frequency files

UTF-8 plain text, one entry per line, is the default. Blank lines and lines starting
with `#` are ignored. To read a column from a ranked file:

```bash
anki-insights frequency-vocabulary words.tsv --language id --word-column 2 --delimiter tab --skip-lines 1 --limit 3000
```

Columns are 1-based. `--delimiter` accepts `tab`, `comma`, `space`, or a single
character; without it columns split on whitespace. Quoted multiline CSV cells
are supported. `--limit` counts distinct words in source order.

## Outputs

| Folder | Contents |
| --- | --- |
| `data/<language>/sources/` | Original frequency files, never overwritten |
| `data/<language>/vocabulary/` | `<code>_deck_words.txt`, `<code>_frequent_words.txt`, `<code>_missing_words.txt` |
| `data/<language>/reports/` | Deduplication and frequency-selection CSVs |
| `data/shared/backups/` | Inversion backups |

`--output-dir` overrides vocabulary/report directories. Frequency deduplication also
accepts `--report-path`. Refreshing either inventory invalidates the previous missing
list. Regenerate inventories after changing tokenization; generated files are not
source data and are excluded from Git.

## Python API

```python
from anki_insights import build_tokenizer, dedup_texts, find_missing_words

result = dedup_texts(["Baca buku", "baca buku", "membaca"], build_tokenizer("id"))
assert result.keep_ids == [1, 3]
assert result.duplicate_ids == [2]
assert find_missing_words(["BACA"], ["baca", "membaca"]).missing_words == ["membaca"]
```

Custom tokenizers implement `tokenize(text) -> set[str]`; optional `tokenize_many`
supports batching. Custom tokenizers control their own word semantics. Anki markup
extraction is shared across built-in deduplication, vocabulary, and frequency workflows.

The [warehouse application](../warehouse/README.md) has its own `anki-warehouse`
commands and separate hanzi matching rules.
