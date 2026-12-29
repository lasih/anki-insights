# Language profiles

Set the profile in [your workflow](workflows.md). Install extras from the repository with `python -m pip install -e '.[es]'`, replacing `es` with the codes you need. Combine extras as `'.[en,es,ru,zh]'`.

| Profile | Extra needed | Missing-word comparison |
| --- | --- | --- |
| `plain` | None | Written forms in source order. |
| `en` English | `en` for comparisons | Base forms on both sides, sorted alphabetically. `allowed` covers `allow`. |
| `es` Spanish | `es` for comparisons | Written forms, verb lookup and spaCy lemmas. `tengo` covers `tener`. |
| `id` Indonesian | None | Dictionary forms on both sides. `membaca` covers `baca`. |
| `ru` Russian | `ru` for comparisons | Written and dictionary forms. `книги` covers `книга`. |
| `zh` Mandarin | `zh` for maintenance | Jieba segmentation assisted by source words. |

## Matching and review

[Frequent-word selection](frequent-words.md) uses the comparison rules above and skips individual US spellings when `en-AU` is active. “Set the color” can cover `set`. Only an Australian form such as `colour` or `colours` covers `colour`. Duplicate tags and vocabulary exports always use written forms. Case and equivalent Unicode spellings are normalized. Internal apostrophes, hyphens, joiners and combining marks stay attached. Use `plain` for languages with clear word boundaries.

- **English** treats straight and curly apostrophes alike during comparison. A standalone `saw` can cover both `saw` and `see`. Sentence context helps resolve ambiguity. Shared spellings such as `fulfilled` and `enrolling` count towards `fulfil` and `enrol` on the Australian list. Australian selection flags `fulfill` and `enroll`.
- **Spanish** distinguishes `si` from `sí`. Selected variants such as `video` and `vídeo` share comparison coverage. Reflexive verbs and short phrases can be ambiguous.
- **Indonesian** handles variants such as `nggak` and `enggak`. `makan` and `makanan` stay separate. Unknown forms can be missed.
- **Russian** ignores optional stress marks and distinguishes `е` from `ё` in written words. Verb aspects stay separate. Fronts with letters but no Cyrillic trigger a warning and remain in the results.
- **Mandarin** needs one complete word per line. Trailing sense numbers are ignored. Standard Jieba segmentation drives duplicate tagging and exports. The `regenerate_note_fields` step rebuilds `Pinyin` from `Front` using spoken tones, `5` for neutral tone and `v` for `ü`. Failed generation clears the old value and flags the note. Review names and ambiguous readings.

## Bundled lists

The [list map](../word-lists.json) points to the editable checklists. Keep one unique entry per line and preserve the intended report order. Review source notices before rebuilding or sharing data.

- [English sources](../data/english/sources/NOTICE.md) · The default [Australian English 10,000](../data/english/sources/australian_10000.txt) combines the [3,065 foundation](../data/english/sources/frequent_words.txt) and [6,935 advanced](../data/english/sources/advanced_words.txt) targets. An advanced word used in a foundation sentence counts towards overall coverage.
- [Spanish sources and verb lookup](../data/spanish/sources/NOTICE.md) · 3,000 headwords in approximate frequency order, favouring Mexican Spanish, and 39,041 verb forms.
- [Indonesian sources and lookup](../data/indonesian/sources/NOTICE.md) · Approximate learner frequency order.
- [Russian sources and build](../data/russian/sources/NOTICE.md) · 3,800 entries from ranked and frequency data.
- [2025 HSK syllabus](https://hsk.cn-bj.ufileos.com/3.0/%E6%96%B0%E7%89%88HSK%E8%80%83%E8%AF%95%E5%A4%A7%E7%BA%B21219.pdf) · Levels 1–6 in syllabus order, with repeated spellings combined.

### English comparisons

Before drafting, run `python -m pytest -q tests/test_english_advanced.py` with the English extra installed. The checks put each target in a short test frame and require exactly one advanced match. They also check tricky usages in sentences. To verify actual deck coverage, audit the advanced draft on its own against the 6,935 targets, then audit the combined deck against all 10,000. Review the meaning of each match, especially ambiguous forms such as `axes` for `axe` or `axis`.

With Anki open, preview the combined list or use a one-off override for either level. The [comparison-only workflow](../examples/english-coverage.json) writes `vocabulary/en_missing.txt` for the 🇦🇺 deck with no maintenance steps or flips. It leaves notes, tags and scheduling unchanged.

```bash
anki-insights --deck en --compare --dry-run
anki-insights --config examples/english-coverage.json --deck en --compare
anki-insights --deck en --compare-en data/english/sources/frequent_words.txt --dry-run
anki-insights --deck en --compare-en data/english/sources/advanced_words.txt --dry-run
```
