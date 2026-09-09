# Deduplication

`Deduplicator.analyze` implements order-sensitive vocabulary coverage. `KEEP` adds new tokens, `DUPLICATE` introduces none, and `EMPTY` is also included in duplicate IDs. An `initial_seen` set seeds coverage without being mutated. Result rows retain the original six CSV columns.

```python
from anki_insights import Deduplicator, MandarinTokenizer

result = Deduplicator(MandarinTokenizer(), "Hanzi").analyze(notes)
```

`run_deduplication(config, tokenizer)` fetches notes, validates the front field, exports CSV, optionally tags, and optionally persists accumulated vocabulary. The Python `DedupConfig` defaults to tagging; pass `tag_duplicates=False` or `dry_run=True` to prevent that. See [cache semantics](../migration.md#cache-semantics) before using `token_cache_path`.

::: anki_insights.deduplicate
