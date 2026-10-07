# Indonesian 🇮🇩

Run from the repository root:

```bash
anki-insights frequency-vocabulary data/indonesian/sources/frequent_words.txt --language id
anki-insights deck-vocabulary --deck '🇨🇳::🇮🇩' --language id
anki-insights missing-words --language id
anki-insights dedup --deck '🇨🇳::🇮🇩' --language id --no-tag-duplicates
anki-insights dedup --deck '🇨🇳::🇮🇩' --language id
```

Word lists go to `data/indonesian/vocabulary/`; CSVs go to `data/indonesian/reports/`.
See [usage](../../docs/usage.md) for matching rules and frequency selection.
