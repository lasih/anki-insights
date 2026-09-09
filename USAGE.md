# Command Usage Guide

All commands default to `--anki-url http://localhost:8765` (Anki + AnkiConnect running).
**Preview-first:** every destructive command is a *dry run* unless `--apply` is passed.

## dedup — flag notes that introduce no new vocabulary

```bash
# Live deck: report only
anki-insights dedup --deck "MyDeck" --language en

# Live deck: report + tag duplicates + persist token cache
anki-insights dedup --deck "MyDeck" --language en \
    --tag-duplicates --cache-path token-cache.json

# Offline file (no Anki): CSV/TXT/JSON/JSONL
anki-insights dedup --input notes.csv --language en

# Demo (no args): runs "hello world" × 2
anki-insights dedup
```

| Flag | Purpose |
|---|---|
| `--language en\|zh\|ja\|vi\|id\|fr\|es` | Tokenizer (default `en`) |
| `--field Back` | Field to deduplicate on (default `Front`) |
| `--output-dir out/` | Where `dedup_*.csv` lands (default `reports/`) |
| `--tag-duplicates` / `--duplicate-tag "x"` | Tag dups (default tag `token_duplicate`) |
| `--dry-run` | Skip tagging + cache write |

## invert — create reversed copies (front ↔ back)

```bash
# Preview how many notes will be created (no writes)
anki-insights invert --source-deck "MyDeck" --target-deck "MyDeck::Rev"

# Actually create them
anki-insights invert --source-deck "MyDeck" --target-deck "MyDeck::Rev" --apply
```

| Flag | Purpose |
|---|---|
| `--model-name "Basic (and reversed card)"` | Note type for inverted copies |
| `--front-field` / `--back-field` | Fields to swap (defaults `Front`/`Back`) |
| `--source-tag` / `--target-tag` | Tags marking source / created notes |
| `--batch-size 1000` | Notes per AnkiConnect write (default 500) |
| `--backup-root bak/` | Snapshot + journals dir (default `backup/`) |

## prune — remove notes whose fields exceed a word limit

```bash
# Preview over-length notes (max 10 words)
anki-insights prune --deck "MyDeck"

# Actually delete them (snapshot first)
anki-insights prune --deck "MyDeck" --max-words 15 --apply

# Mandarin word counting (jieba)
anki-insights prune --deck "MyDeck" --language zh --apply
```

| Flag | Purpose |
|---|---|
| `--max-words N` | Word limit per field (default 10) |
| `--language zh` | Use jieba segmentation for counting |
| `--dry-run` | Force preview even with `--apply` |

## Notes

- Reports go to `reports/`; prune/invert snapshots to `backup/` — both are gitignored.
- Every command supports `--help` for full option docs.