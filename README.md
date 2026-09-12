# anki-insights

Deduplicate, invert, and flag Anki notes from a small Python API or CLI.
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
anki-insights less-than-words 3 --deck "French" --language fr --dry-run
anki-insights less-than-words 3 --deck "French" --language fr
anki-insights over-words 12 --deck "French" --language fr
anki-insights over-words 12 --deck "Mandarin" --language zh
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
anki-insights dedup --deck "French" --language fr
anki-insights dedup --deck "French" --language fr --no-tag-duplicates
anki-insights dedup --language en  # Small offline demo
```

Dedup processes notes in the order returned by AnkiConnect. It keeps a note when
its normalized front contributes at least one unseen token. Notes adding no new
vocabulary, including empty fronts, receive `token_duplicate`. This is vocabulary
coverage: after keeping “apple” and “banana”, “apple banana” is a duplicate.
The back is ignored. CSV reports go to `reports/` (`--output-dir` to override).
Reports and token caches replace their previous files only after the new contents
have been written successfully, so a failed write preserves the previous file.

`--cache-path tokens.json` retains seen vocabulary for incremental runs. Reusing a
cache against the same deck can mark previously kept notes as duplicates because
their vocabulary is already seen. Omit it for a fresh analysis.

## Invert

```bash
anki-insights invert --source-deck "French" --target-deck "French reversed"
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
Front and back field names must be non-empty and different. Each tagging option
accepts one non-empty tag without whitespace.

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
consume this iterator with bounded fetch and tokenization batches. Dedup uses
spaCy's pipeline in batches of at most 256 fronts, preserving note order and the
same vocabulary decisions. Custom tokenizers can implement the optional
`BatchTokenizer.tokenize_many(texts)` interface; ordinary `tokenize(text)`
implementations continue to work. Batch implementations must return exactly one
token set per input text, in order.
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
  text.py         Field extraction, HTML, word counting
  tokenizers.py   Language tokenizers
  deduplicate.py  Vocabulary analysis, CSV, cache and tagging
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
