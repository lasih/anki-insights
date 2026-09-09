# Inversion and pruning

Library calls preserve their existing apply-by-default behavior. Set `dry_run=True` to inspect plans without changing Anki.

```python
from anki_insights import InvertConfig, Inverter, PruneConfig, prune_long_cards

preview = Inverter(InvertConfig(
    "http://localhost:8765", "English", "English production", dry_run=True,
)).run()

preview = prune_long_cards(PruneConfig(
    "http://localhost:8765", "Mandarin", language="zh", dry_run=True,
))
```

`PruneResult.removed_ids` retains the legacy meaning: selected IDs, even during a dry run. Check `dry_run` to determine whether deletion occurred. Snapshots preserve note content only. Pruning deletes notes and every card generated from them.

::: anki_insights.invert

::: anki_insights.prune
