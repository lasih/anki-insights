# Mandarin 🇨🇳

Run from the repository root:

```bash
anki-insights frequency-vocabulary data/mandarin/sources/hsk_6.txt --language zh
anki-insights deck-vocabulary --deck '🇨🇳::🇨🇳' --language zh
anki-insights missing-words --language zh
anki-insights dedup --deck '🇨🇳::🇨🇳' --language zh --no-tag-duplicates
anki-insights dedup --deck '🇨🇳::🇨🇳' --language zh
```

Word lists go to `data/mandarin/vocabulary/`; CSVs go to `data/mandarin/reports/`.
See [usage](../../docs/usage.md) for matching rules and frequency selection.

After changing Mandarin duplicate tags, run `anki-warehouse check` to mirror
`token_duplicate` to its English and Indonesian translations, including removals.
