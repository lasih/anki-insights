# anki-insights

**Understand what your decks teach. Make room for what comes next.**

A Python package and command-line toolkit for maintaining English vocabulary and learning Mandarin with Anki. Analyze vocabulary coverage, review note quality, plan small batches of new material, and maintain your collection with explicit previews.

## What you can do

- **Explore a deck:** a searchable, self-contained HTML dashboard, machine-readable JSON, and a deduplication CSV.
- **Keep your deduplication workflow:** the original order-sensitive, language-aware vocabulary redundancy algorithm and public Python API remain available.
- **Compare vocabulary:** measure which words in candidate material already appear in a reference collection.
- **Plan your next notes:** select a sequence introducing a configurable number of new tokens per prompt.
- **Audit Mandarin:** traditional-to-simplified normalization, word segmentation, long-prompt detection, and audio-presence checks.
- **Maintain notes:** preview reversed copies and length-based pruning, with note snapshots before applied changes.
- **Work offline:** import JSON, headered CSV/TSV, or plain text. Reports need no server, account, or external assets.
- **Save routines:** named TOML profiles for English and Mandarin.

## Install

Python 3.11 or later:

```bash
python -m pip install .
python -m spacy download en_core_web_sm
anki-insights doctor --language en --offline
anki-insights doctor --language zh --offline
```

The base package includes English/Mandarin dependencies. English works without its spaCy model using surface words, with a warning; installing the model enables lemmatization and can change duplicate classifications. French/Spanish also use spaCy models. Install `.[japanese]`, `.[vietnamese]`, or `.[languages]` for additional language dependencies.

For development: `python -m pip install -e '.[testing,docs]'`.

## Try it now, without Anki

From this checkout:

```bash
anki-insights run --config examples/profiles.toml
```

Open `examples/reports/english/index.html` or `examples/reports/mandarin/index.html`. These reports use the bundled sample notes, not your collection.

```bash
anki-insights analyze --input examples/fixtures/mandarin.json \
  --language zh --output-dir reports/mandarin

anki-insights plan --input examples/fixtures/mandarin.json \
  --reference examples/fixtures/mandarin_reference.json --language zh --max-new 2
```

## Use your collection

Open Anki with [AnkiConnect](https://git.sr.ht/~foosoft/anki-connect) installed. The default endpoint is `http://localhost:8765`; all connected commands accept `--anki-url`. If configured, put your API key in the `ANKI_CONNECT_API_KEY` environment variable.

```bash
anki-insights doctor --language zh
anki-insights decks
anki-insights models

anki-insights analyze --deck "English" --language en --output-dir reports/english
anki-insights analyze --deck "Mandarin" --language zh --field "Hanzi" \
  --back-field "Meaning" --output-dir reports/mandarin

# Export note content for offline analysis or reference vocabulary.
anki-insights snapshot --deck "Mandarin" --output-dir backup

# Report only by default; opt in to tagging after reviewing the CSV.
anki-insights dedup --deck "English" --language en
anki-insights dedup --deck "English" --language en --tag-duplicates

# Preview production-practice notes, then explicitly apply.
anki-insights invert --source-deck "English" --target-deck "English production"
anki-insights invert --source-deck "English" --target-deck "English production" --apply

# Preview note pruning; Mandarin word counts use segmentation.
anki-insights prune --deck "Mandarin" --language zh --max-words 15
```

Deck searches include subdecks, following [Anki search behavior](https://docs.ankiweb.net/searching.html#tags-decks-cards-and-notes).

## Understand deduplication

This package's original algorithm measures **new vocabulary**, not identical wording or equivalent meaning. In input order, it keeps a note if its tokens add anything to the accumulated vocabulary. Otherwise it marks the note redundant. Empty text is classified `EMPTY` and included in `duplicate_ids`.

| Prompt | Result | Reason |
| --- | --- | --- |
| apple banana | KEEP | introduces apple and banana |
| cherry | KEEP | introduces cherry |
| banana cherry | DUPLICATE | both tokens appeared earlier |

Grammar, context, pronunciation, and retrieval practice can make a vocabulary-redundant note useful. The audit reports repeated text separately. Neither vocabulary presence nor a suggested study plan measures mastery.

```python
from anki_insights import MandarinTokenizer, analyze_deck, dedup_texts, load_notes, write_report

result = dedup_texts(["我喜欢学习中文", "我喜歡學習中文"], MandarinTokenizer())
print(result.keep_ids, result.duplicate_ids)

report = analyze_deck(load_notes("examples/fixtures/mandarin.json"),
                      MandarinTokenizer(), language="zh")
write_report(report, "reports/mandarin")
```

## Compatibility and collection changes

Version 2 preserves `Deduplicator.analyze`, `dedup_texts`, result fields, CSV columns, tokenization defaults, and greedy deduplication decisions. CLI defaults changed: dedup no longer tags automatically; inversion and pruning require `--apply`. Existing Python configuration defaults remain compatible, so `DedupConfig` still tags by default and `InvertConfig`/`PruneConfig` still apply unless `dry_run=True`.

`prune --apply` deletes **notes and all their cards**, including cards in other decks. Its JSON snapshot preserves note content, not scheduling, review history, or media files; use Anki's own collection backup for full recovery. Inversion saves source snapshots and source/created ID mappings. A timed-out write is not automatically retried because it may already have completed.

The legacy `--cache-path` is accumulated vocabulary, **not** a tokenization speed cache. Rerunning the same notes against it can mark every note redundant. Use separate files per language/tokenizer and only for intentionally incremental inputs. `--dry-run` prevents both tagging and cache updates.

## Development

```bash
python -m pytest --cov=anki_insights
ruff check src tests
ruff format --check src tests
mypy src/anki_insights
mkdocs build --strict
python -m build
```

The suite includes frozen pre-revamp dedup outputs, Mandarin script equivalence, offline CLI workflows, transport failures, preview behavior, and snapshot failure handling. See [getting started](docs/getting_started.md), [workflows](docs/workflows.md), and [migration notes](docs/migration.md).
