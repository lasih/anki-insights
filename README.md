# anki-insights

Deduplicate, invert, flag, and audit vocabulary in Anki notes from a Python API or CLI.
Live commands require Anki running with AnkiConnect (default: `http://localhost:8765`).

## Install

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

The base install supports whitespace word-count flags and inversion. For language-aware
word counts and deduplication:

```bash
python -m pip install -e '.[nlp]'
python -m spacy download en_core_web_sm
# Optional: fr_core_news_sm or es_core_news_sm
```

Supported languages: English (`en`), French (`fr`), Spanish (`es`), Indonesian (`id`),
Mandarin (`zh`), Japanese (`ja`), and Vietnamese (`vi`). English, French, and Spanish
use a blank spaCy tokenizer when their model is unavailable; install the model for
lemmatization. NLP libraries load only when their tokenizer is constructed.

## Flag phrases by length

```bash
anki-insights less-than-words 5 --deck "🇮🇩" --language id
anki-insights over-words 12 --deck "🇦🇺" --language en
```

These add `less_than_3_words` and `over_12_words` respectively. Only the `Front` field
is counted; use `--field "Expression"` if your front field has a different name.
Comparisons are strict: a three-word front is not flagged by `less-than-words 3`.
Thresholds must be non-negative integers.

Use `--language` to count words with the appropriate segmenter: Jieba for Mandarin,
Sudachi for Japanese, Underthesea for Vietnamese, and spaCy for English, French,
Spanish, and Indonesian. For example, `你好世界你好` counts as three words with
`--language zh`. Repetitions count individually; dedup's unique-token sets are
never used for word counts. A segmenter is loaded once per analysis. Word counts
use spaCy's built-in language rules and do not load a trained model.

Without `--language`, counting uses whitespace; unspaced text then counts as one
word. Word units must contain a letter or number. Language tokenizers determine
boundaries, including contractions and compounds; whitespace mode counts each
contraction or hyphenated word once. HTML formatting, scripts, styles, images,
sound markers, and standalone punctuation do not count. Line breaks and block
elements separate words. An empty or missing front counts as zero.

Tags are additive, matching dedup's tagging behavior. Rerunning is harmless, but
editing a front does not remove an earlier tag automatically. Use Anki's browser
query `tag:less_than_3_words` or `tag:over_12_words` to review and prune notes.
The commands tag notes; they do not delete them. `--dry-run` reports matches without
adding tags. All live commands accept `--anki-url`.

## Deduplicate

```bash
anki-insights dedup --deck "🇦🇺" --language en
anki-insights dedup --deck "🇮🇩" --language id --no-tag-duplicates
anki-insights dedup --language en  # Small offline demo
```

Dedup processes notes in the order returned by AnkiConnect. It keeps a note when
its normalized front contributes at least one unseen token. Notes adding no new
vocabulary, including empty fronts, receive `token_duplicate`. This is vocabulary
coverage: after keeping “apple” and “banana”, “apple banana” is a duplicate.
The back is ignored. CSV reports go to `reports/` (`--output-dir` to override).

`--cache-path tokens.json` retains seen vocabulary for incremental runs. Reusing a
cache against the same deck can mark previously kept notes as duplicates because
their vocabulary is already seen. Omit it for a fresh analysis.

## Find missing frequent words

Use a frequency list you choose to find vocabulary absent from your decks. The
three commands share UTF-8 text files with one distinct normalized word per line.
Only `deck-vocabulary` needs Anki running with AnkiConnect. These commands read
notes without adding tags or changing cards.

```bash
# 1. Read the Indonesian deck's target-language field (Front by default).
anki-insights deck-vocabulary --deck "🇮🇩" --language id

# 2. Tokenize your downloaded frequency file (supply your own path).
anki-insights frequency-vocabulary /path/to/indonesian-frequency.txt --language id

# 3. Compare the saved lists and write the review list.
anki-insights missing-words --language id
```

The commands write these files under `vocabulary/` (ignored by Git):

| File | Contents | Order |
| --- | --- | --- |
| `id_deck_words.txt` | All distinct tokens in the selected deck fields | Alphabetical |
| `id_frequent_words.txt` | Distinct tokens from your frequency file | First source line containing each token |
| `id_missing_words.txt` | Frequent tokens absent from the deck inventory | Same order as the frequent list |

`missing-words` prints deck/frequency vocabulary sizes, covered/missing counts,
and the percentage of distinct frequent tokens found in the deck. An empty
frequency list reports `coverage=n/a`. Review the missing words, write sentences
containing them, add those notes in Anki, then rerun steps 1 and 3. Rerun step 2
when you change your frequency source or its parsing options. Each command
replaces its own output after successful processing; inventories are snapshots,
so words removed from the deck disappear on the next export.

Use `--language en` for English and `--language zh` for Mandarin; their filenames
start with `en_` and `zh_`. All currently supported languages work, and aliases
such as `indonesian` and `mandarin` use the same canonical filenames. Use
`--output-dir PATH` on all three commands to keep another set of inventories.

The deck export includes every note returned by the deck search, including new,
suspended, and buried cards, and subdecks. It reads only `Front`; use
`--field Expression` or `--field Back` when that holds your target-language text.
Missing fields produce an error to prevent misleading coverage results; empty
fields count toward `empty` in the summary. Repeat `--deck` to combine multiple
decks in one language inventory (overlapping notes count once):

```bash
anki-insights deck-vocabulary --language en --deck "English" --deck "English extra"
```

Include every desired deck on each export: separate exports for the same language
and output directory replace one another.

### Frequency file formats

By default the importer tokenizes each complete line, so use a file containing
only target-language words or text. Blank lines and lines beginning with `#` between
records are ignored, as is a UTF-8 BOM. Use `--word-column` to exclude translations, counts,
or other metadata; columns are **1-based** and split on whitespace by default.
There is no automatic language detection or dictionary-based spelling check.

```bash
# Lines such as: 1 saya 987654
anki-insights frequency-vocabulary frequency.txt --language id --word-column 2

# Tab-separated rank, word, count, translation, with one header line
anki-insights frequency-vocabulary frequency.tsv --language id \
  --word-column 2 --delimiter tab --skip-lines 1

# CSV word,count rows (quoted and multiline cells supported)
anki-insights frequency-vocabulary frequency.csv --language en \
  --word-column 1 --delimiter comma

# Audit only the first 3,000 distinct tokens from the saved frequency list
anki-insights missing-words --language id --limit 3000
```

The input must already be ordered from most to least frequent: counts are not
used to sort it. Tokens first encountered on the same line are sorted
alphabetically, so use one word entry per line to preserve precise priority.
`frequency-vocabulary --limit N` optionally limits the saved list itself.
Limits count distinct normalized tokens, which can differ from source entries
when one entry splits into several words. Use UTF-8 files; convert other encodings
before import. Malformed quoted rows and rows missing the selected column fail
with the starting line number and preserve the previous inventory. Limits stop
processing after the requested distinct words; remaining rows are not parsed.

### What counts as coverage

Both sources use the same cleanup, Unicode/case/apostrophe normalization, and
language tokenizer. HTML, script/style content, sound/image markers, cloze labels
and hints (including nested clozes), punctuation-only tokens, and digit-only numbers
are excluded. Media elements separate adjacent words. Common
function words and written number words such as `one`, `two`, `dua`, and `tiga`
are retained. Words are matched as whole tokens, so `art` is not covered by `cart`.

English, Indonesian, French, and Spanish use spaCy's blank language rules and
**surface forms**, independent of installed trained models. Thus `dog` and `dogs`
remain separate; Indonesian affixes remain distinct, and spaCy determines how
contractions and compounds split. This differs from dedup's model-based
lemmatization, so dedup token caches should not be used as these inventories.
Mandarin uses Jieba and, when OpenCC is installed, converts traditional characters
to simplified characters before segmentation. Japanese retains the existing
Sudachi dictionary forms; Vietnamese retains Underthesea's compound tokens.
Regenerate both inventories after changing tokenizer libraries, dictionaries,
or OpenCC availability.

This measures presence in the selected text, not mastery, every meaning of a
word, or complete language coverage. Segmenters can split a standalone frequency
entry differently from the same characters in a sentence, especially in Mandarin.
Review unexpected gaps and choose a frequency source suited to your goals.

The same operations are available offline through the Python API:

```python
from anki_insights import (
    build_vocabulary_tokenizer,
    deck_vocabulary,
    frequency_vocabulary,
    find_missing_words,
    save_words,
)

tokenizer = build_vocabulary_tokenizer("id")
notes = [{"noteId": 1, "fields": {"Front": {"value": "Saya makan nasi."}}}]
deck = deck_vocabulary(notes, tokenizer)
frequent = frequency_vocabulary(["saya", "makan", "minum"], tokenizer)
result = find_missing_words(deck.words, frequent)
assert result.missing_words == ["minum"]
save_words(result.missing_words, "vocabulary/id_missing_words.txt")
```

`export_deck_vocabulary(..., client=...)` runs the live export;
`import_frequency_vocabulary(...)` and `export_missing_words(...)` are the file
workflow adapters. Each accepts `output_dir=`. Deck note bodies and spaCy inputs
are processed in bounded batches; only the note IDs and distinct vocabulary grow
with collection size.

## Invert

```bash
anki-insights invert --source-deck "🇮🇩" --target-deck "🇦🇺"
```

Invert excludes source notes tagged `copied_source`, skips blank fronts/backs,
and creates copies with the fields swapped, preserving HTML. It tags successfully
copied sources `copied_source` and their new notes `copied_inverted`; failed
creations leave their sources untagged. Originals are unchanged apart from tags.
A timestamped `backup/` directory contains `snapshot.json`, `created.jsonl`, and
`run_summary.json`. Snapshots are saved before creating notes. Each completed
batch is tagged before the next batch is created. The journal records source and
target IDs before tagging, so completed copies remain identifiable if a later
request fails. A failed run may have completed earlier batches; the final summary
is written only after the run succeeds. Use `--front-field`, `--back-field`,
`--model-name`, `--source-tag`, `--target-tag`, or `--backup-root` as needed.

## Python API

```python
from anki_insights import less_than_words, over_words, run_word_flag

notes = [{"noteId": 1, "fields": {"Front": {"value": "Bonjour le monde"}}}]
assert less_than_words(notes, 4) == [1]
assert over_words(notes, 3) == []

mandarin = [{"noteId": 2, "fields": {"Front": {"value": "你好世界你好"}}}]
assert over_words(mandarin, 2, language="zh") == [2]

# Live tagging, or dry_run=True to preview:
result = run_word_flag("French", 12, "over", language="fr", dry_run=True)
print(result.tag, result.note_ids, result.total)
```

```python
from anki_insights import dedup_texts, SpacyTokenizer

result = dedup_texts(
    ["Bonjour le monde", "Bonjour monde"],
    tokenizer=SpacyTokenizer("fr_core_news_sm"),
)
print(result.keep_ids, result.duplicate_ids)  # One-based IDs for plain text
```

`Deduplicator.analyze`, `less_than_words`, and `over_words` accept note iterables
and run offline. `run_deduplication`, `Inverter`, and `run_word_flag` accept an
optional `client=` for testing or custom connections. `AnkiClient(batch_size=500)`
bounds note-fetch, creation, and tagging requests while preserving order.
`AnkiClient.iter_notes(ids)` fetches notes lazily. Dedup and word-count runners
consume this iterator, so fetched note bodies occupy at most one batch at a time.
Returned IDs and dedup report rows still grow with the collection. Inversion keeps
the source snapshot in memory, then builds and creates copies one batch at a time.

## Layout and development

The repository keeps application code, tests, and automation separate:

```text
.github/workflows/  CI checks and package releases
src/anki_insights/  Installable package
tests/             Tests, shared helpers, and pytest fixtures
pyproject.toml     Package metadata, dependencies, and tool settings
MANIFEST.in        Test files included in source distributions
README.md          Usage and architecture
requirements.txt   Convenience install of development/NLP extras
```

Reports, backups, build output, and tool caches are generated data and ignored by
Git; existing tracked reports are retained. Shared test doubles live in
`tests/helpers.py`; `tests/conftest.py` only defines fixtures.

One flat package keeps each responsibility in one module:

```text
src/anki_insights/
  __init__.py     Public API
  anki.py         AnkiConnect transport, note types, batching
  text.py         Field extraction, HTML, cloze text, word counting
  storage.py      Atomic file replacement shared by reports and inventories
  tokenizers.py   Language tokenizers
  deduplicate.py  Vocabulary analysis, CSV, cache and tagging
  vocabulary.py   Deck inventories, frequency-file import and missing words
  invert.py      Reversed copies and backups
  prune.py       Word-count filters and tagging
  cli.py         Command adapters
```

The former internal `core.*` and `io.html_utils` paths have been consolidated.
Import from `anki_insights` or the corresponding flat module. Public imports from
`anki_insights.deduplicate`, `anki_insights.invert`, and `anki_insights.tokenizers`
remain available. Dependencies and tool settings live in `pyproject.toml`;
`requirements.txt` installs the NLP and development extras from that file.

```bash
python -m pip install -e '.[nlp,testing]'
ruff check .
ruff format --check .
mypy src/anki_insights
pytest --cov=anki_insights
python -m build
```

Tests use fake clients and do not require a running Anki instance. Tests for
optional language libraries skip when those libraries are not installed.
