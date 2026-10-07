# Indonesian 🇮🇩

There are two Indonesian deck contexts:

| Deck | Purpose | Note type |
| --- | --- | --- |
| `🇨🇳::🇮🇩` | Indonesian translations for the Chinese workflow | `Lang` |
| `🇮🇩` | Indonesian source cards learned through English | `Lang::Indonesian` |
| `🇮🇩::🇦🇺` | English inversions of the Indonesian parent | `Lang::Indonesian` |

For the Indonesian parent, create notes with Indonesian Front and English Back;
both fields must contain readable text. Leave Sequence for the sync to generate.
Run from the repository root with AnkiConnect available:

```bash
anki-warehouse sync-indonesian --dry-run
anki-warehouse sync-indonesian
```

This runs Indonesian vocabulary deduplication, numbers sources with the expected
type and fields in creation order, and creates or updates safe English inversions.
Only the exact `🇮🇩` parent is analyzed; children are excluded. Sequence is the
machine-maintained business key: sync matches existing numbers before renumbering
both sides, so edits and gap closure preserve the English note. Notes without a
number can be adopted through a unique reversed field pair. Existing source-link
tags are removed on sync. Plans and reports go to
`data/shared/backups/indonesian_sync_*/`. See the
[workflow contract](../../warehouse/README.md#indonesian-to-english-sync).

Notes with missing translations, wrong types/fields, or ambiguous matches receive
visible quality tags while other notes continue to synchronize. Unsafe inversions
keep their Front/Back; known pairs can still move their Sequence together.
Conflicting keys are retained for review. Search
`tag:anki_insights::indonesian::quality::*` in Anki's browser, or
`tag:anki_insights::indonesian::quality::missing_back` for missing English
translations. Fix the notes and rerun to clear resolved tags. Content issues and
orphans return exit code 0; the command reports issue and skipped-source counts.

For vocabulary inventory and standalone analysis of the Chinese translation deck:

```bash
anki-insights frequency-vocabulary data/indonesian/sources/frequent_words.txt --language id
anki-insights deck-vocabulary --deck '🇨🇳::🇮🇩' --language id
anki-insights missing-words --language id
anki-insights dedup --deck '🇨🇳::🇮🇩' --language id --no-tag-duplicates
anki-insights dedup --deck '🇨🇳::🇮🇩' --language id
```

Word lists go to `data/indonesian/vocabulary/`; CSVs go to `data/indonesian/reports/`.
See [usage](../../docs/usage.md) for matching rules and frequency selection.
