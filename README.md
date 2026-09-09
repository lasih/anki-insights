# anki-insights

Deduplicate, invert, and prune Anki decks through [AnkiConnect](https://git.sr.ht/~foosoft/anki-connect).

| Command | Purpose |
|---|---|
| `dedup` | Flag notes that introduce **no new vocabulary** (token-level, language-aware). |
| `invert` | Create **reversed copies** of notes (front ↔ back) with durable snapshots. |
| `prune`  | Remove notes whose fields exceed a **word-count limit** (snapshot first). |

## Install

```bash
python -m venv .venv
.venv/bin/pip install -e .        # or add [languages] for japanese/vietnamese support
.venv/bin/anki-insights --help
```

Requires Python 3.11+ and Anki with AnkiConnect enabled (`http://localhost:8765` by default).

## Usage

### dedup — offline or live

```bash
# Offline: analyze a CSV/TXT/JSON/JSONL of notes, no Anki needed
anki-insights dedup --input notes.csv --language en

# Live: analyze a deck; tag duplicates and persist the token cache
anki-insights dedup --deck "MyDeck" --language en \
    --tag-duplicates --cache-path token-cache.json

# Supported languages: en, zh/cn/mandarin, ja, vi, id, fr, es
```

### invert — preview by default, create with --apply

```bash
anki-insights invert --source-deck "MyDeck" --target-deck "MyDeck::Inverted"
anki-insights invert --source-deck "MyDeck" --target-deck "MyDeck::Inverted" --apply
```

### prune — preview by default, delete with --apply

```bash
anki-insights prune --deck "MyDeck" --max-words 15
anki-insights prune --deck "MyDeck" --max-words 15 --apply
```

## Library

```python
from anki_insights import Deduplicator, Inverter, InvertConfig
from anki_insights.tokenizers import build_tokenizer

result = Deduplicator(build_tokenizer("en"), "Front").analyze(notes)
```

## Layout

- `anki_insights.cli` — typer commands (`dedup`, `invert`, `prune`)
- `anki_insights.core` — transport-agnostic domain logic (deduplicate / invert / prune)
- `anki_insights.anki` — validated AnkiConnect client and capability protocols
- `anki_insights.tokenizers` — language tokenizers + bounded batching/cache

## License

MIT