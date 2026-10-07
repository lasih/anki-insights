# English 🇦🇺

Run from the repository root:

```bash
anki-insights frequency-vocabulary data/english/sources/frequent_words.txt --language en
anki-insights deck-vocabulary --deck '🇨🇳::🇦🇺' --language en
anki-insights missing-words --language en
anki-insights dedup --deck '🇨🇳::🇦🇺' --language en --no-tag-duplicates
anki-insights dedup --deck '🇨🇳::🇦🇺' --language en
```

Word lists go to `data/english/vocabulary/`; CSVs go to `data/english/reports/`.
See [usage](../../docs/usage.md) for matching rules and frequency selection.
