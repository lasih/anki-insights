# Minimize a frequent-word deck

Keep a small set of notes covering the words on your frequency list. **Each word counts independently.** An unfamiliar word, a typo or an American spelling leaves the other matches on that front intact.

With `en-AU` enabled and targets `set` and `colour`, the result depends on the examples in the deck.

| Available fronts | Selected for coverage | In `en_missing.txt` |
| --- | --- | --- |
| “Set the color” | “Set the color” covers `set` | `colour` |
| “Set the color” and “My favourite colour” | Both, one for each target | Neither |
| “Set the color” and “Set the colour” | “Set the colour” covers both | Neither |
| “Color” | None | `set` and `colour` |

## Preview and apply

With Anki open and your [workflow and word lists](workflows.md#word-lists) configured, run a preview first.

```bash
anki-insights --minimize --deck en --dry-run
anki-insights --minimize --dry-run
```

Check the covered, selected, overflow and review counts. The preview writes nothing. Remove `--dry-run` to apply the tags and write reports.

```bash
anki-insights --minimize
```

The flag skips flips, duplicate tagging, field changes and vocabulary exports. It never deletes, moves or suspends cards. Use `--word-lists FILE` for a different list map or `--deck en --compare-en FILE` for a single English text file.

## Use the tags in Anki

| Tag | Meaning |
| --- | --- |
| `freq_word_overflow` | The note covers no targets or adds no required coverage. |
| `freq_word_review` | A selected note contains a possible typo or regional variant. Check the suggestion in the report. |
| `foundation` | Keeps the core and skips automatic field regeneration when enabled. |
| `protected` | Keeps a supplementary example when enabled. |
| `advanced` | Keeps a curated advanced example when enabled. |
| `freq_word_protected` | Keeps a favourite for minimisation alone, independent of the three priority switches. |

[Priority tags](workflows.md#priority-tags) default to enabled. All three give full credit for their target matches even if the note is newer or longer. Each note counts once. The report's `protected` total includes the `foundation` and `advanced` subsets. The highest enabled tag determines the reported reason in order of `protected`, `foundation`, then `advanced`. An exact result is minimal subject to these constraints. To measure a new core's independent minimum, preview it before assigning priority tags.

Use `deck:"🇦🇺" -tag:freq_word_overflow` in Browse or a filtered deck to find the English selection. Search `tag:freq_word_review` for notes to check. Tags alone leave normal scheduling unchanged. Each run considers the whole exact deck, including suspended cards and previous overflow. It adds and removes the first two tags as needed and leaves unrelated tags, including `!DUPLICATED`, alone.

Anki shares tags between all cards on a note. Coverage counts distinct **notes** using the cleaned `Front`. Multiple sibling cards count once, and the tool rejects notes with cards split across decks.

## Configure the selection

The [five-deck selection example](../examples/frequent-words.json) works with `anki-insights --config examples/frequent-words.json --menu`. Choose **2** to preview or **1** to apply. To make selection part of a regular workflow, use these settings alongside `decks` and `word_lists`.

```json
{
  "steps": ["minimize_frequent_word_deck"],
  "frequency_selection": {
    "minimum_coverage": 1,
    "prefer_short_sentences": true,
    "prefer_reviewed_cards": true,
    "language_variants": {"en": "en-AU", "es": "es-MX"}
  }
}
```

These are the default preferences. The step replaces `update_duplicate_tags`. You can still configure `flip_pairs`, `regenerate_note_fields` and `export_vocabulary`. Flips run first. Field updates and exports include overflow notes.

| Setting | Effect |
| --- | --- |
| `minimum_coverage` | Require this many distinct notes per target. If fewer matching notes exist, keep all of them. Repeating a word on one front counts once. |
| `prefer_short_sentences` | Prefer shorter fronts when earlier criteria tie. |
| `prefer_reviewed_cards` | Prefer notes with at least one previously reviewed card when earlier criteria tie. |
| `language_variants` | `en-AU` ignores recognised US spellings when matching individual words and flags selected notes containing them for review. `es-MX` prefers Mexican vocabulary in ties. Use `{}` to disable both or include just one. |

## How to read the result

1. Each [language profile](languages.md) matches fronts against its list. Spelling suggestions never create matches. The [regional rules](../src/anki_insights/frequency/quality.py) cover listed variants and their known English inflections. They allow unrelated words outside the frequency list. Typo checks look for repeated letters and some single-letter errors in unknown English words. These checks can miss mistakes or flag valid words.
2. Protected notes and notes required for scarce words stay in the selection. The solver groups interchangeable notes and solves independent groups of words separately.
3. **Exact** means the smallest number of notes for those matches and constraints. For equal counts, preferences favour fewer regional warnings, fewer suspected typos, fewer estimated off-list words, shorter fronts, reviewed cards and finally lower note IDs. A flagged note can stay if it provides necessary coverage.
4. **Greedy** means at least one group was too large or used up the search budget. The solver favours notes covering the most outstanding targets, then removes redundant selections. The result can be larger than the minimum. Both methods verify coverage before updating tags.

Applying writes two reports under `vocabulary/` or the folder chosen with `--output DIR`.

- `CODE_missing.txt` lists targets missing from the selected notes. A separate ordinary comparison without minimization still checks the full deck and can overwrite this file. Use a separate output folder to keep both.
- `CODE_frequency.jsonl` starts with a summary, including partial coverage in `shortfalls`. Each subsequent line gives a note ID, selection decision, reason, matches and review suggestions. `depends_on_note` lists targets that would lose required coverage if that note left the selection. Search `nid:123` in Anki using the reported ID.

The selection report records the plan before Anki receives tag changes. If a batch fails, preview again to check what remains.
