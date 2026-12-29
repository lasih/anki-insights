# Working with the live deck

Use the project's virtual environment and AnkiConnect v6. Consult `docs/frequent-words.md` for current selection semantics and `docs/languages.md` for language dependencies. Keep a separate run folder under `vocabulary/` for each language. Never replay a previous deck's one-off scripts, row numbers or IDs.

## Snapshot and preview

1. Confirm `getActiveProfile`, deck name, note model, field direction and configured word list. Use `findNotes` with the quoted deck name, then `notesInfo` and `cardsInfo` for every linked card. A parent deck search may also include children. Exclude child-only notes and resolve any split-deck siblings before working on those notes. Anki shares note fields and tags among siblings.
2. Save the raw result arrays as `notes.json` and `cards.json`, along with the active profile and configuration used. Verify ID sets, field names, card owners and exact deck names. Keep original metadata, HTML, sound and media references intact. The helper's cleaned text is for review only.
3. Preview the configured live selection. For example, from the project root with Anki open, run the following for Spanish.

```bash
source .venv/bin/activate
code=es
run=vocabulary/es-run
anki-insights --deck "$code" --minimize --dry-run
```

Compare this with the offline baseline. Resolve unexpected differences in list, profile, note membership, reviewed cards, protections or preferences. The default required coverage is one distinct note per target. Repetitions and sibling cards do not increase that count. Shorter fronts and reviewed cards can break ties.

## Apply an authorised draft

Keep a review-only task offline. When the request includes live changes, limit them to the intended deck and fields.

1. Save a fresh `exportPackage` backup with `includeSched=true` before editing an existing deck. Verify that the archive opens and contains the expected notes and cards. Keep the original JSON snapshots for comparison.
2. Immediately before writing, recheck the profile, model, IDs, field values, modification state, tags, deck membership and scheduling against the baseline. If anything drifted, refresh the snapshot and reconcile affected edits first.
3. Validate additions using `canAddNotesWithErrorDetail` and check for collisions within the draft. Update existing notes by ID using `updateNoteFields` with only changed fields. Use `addNotes` for necessary additions, recording returned IDs. Use small logged batches. Check each outcome and read back fields. On partial failure, stop writes, reconcile actual state and retry only outstanding work. Never blindly replay a batch.
4. Recalculate with the actual IDs and preview the tag changes. If those match the intended selection, apply only the minimisation step and preview once more.

```bash
anki-insights --deck "$code" --minimize --dry-run
anki-insights --deck "$code" --minimize --output "$run/applied"
anki-insights --deck "$code" --minimize --dry-run
```

Use the same explicit `--config` on all commands if a specific workflow was chosen. Keep ordinary comparisons in separate directories. The default workflow can change unrelated tags and fields. Avoid general maintenance, automatic flips and direct collection database writes.

## Verify the result

- Re-read live data. Expect zero remaining tag changes. Compare all intended pairs, original IDs, models, card ownership, unrelated fields and tags against the ledger. Verify prior reps, lapses, interval, due date, queue, scheduling state and flags. Investigate discrepancies before claiming success.
- Check `CODE_frequency.jsonl`, `CODE_missing.txt` and every `freq_word_review` warning. The report records the plan before tag writes. Confirm that the actual selected ID set matches it. Re-run the offline check on that subset alone. Require full coverage and zero shortfalls for a completed run.
- Retain `freq_word_protected` notes and preserve unrelated tags such as `!DUPLICATED`. Existing redundant notes receive `freq_word_overflow`. Tags leave scheduling intact. Never delete, suspend, move or recreate studied cards as part of minimisation.
- For the Aussie deck the selection search is `deck:"🇦🇺" -tag:freq_word_overflow`. Substitute the exact configured deck and check returned IDs, especially with subdecks. For each practice group use an exact ID search such as `deck:"🇦🇺" nid:123,456` and verify the result set through `findNotes`. Replace sample IDs with real IDs.
- Compare the final selected TSV with the verified pairs. For a Basic foundation deck use `#separator:tab`, `#html:true`, the actual note type and deck, `#tags:foundation` and `#columns:Front` followed by a tab and `Back`. Keep that export separate from the backup containing review history.

## Field encoding

For new plain sentences, use `html.escape(text, quote=False)` once when preparing HTML fields for AnkiConnect or an HTML-enabled TSV. This escapes literal `&`, `<` and `>` while preserving apostrophes. Use a TSV writer for field quoting. Preserve existing HTML and media separately.

Leave **Allow HTML in fields** enabled for this prepared file. Plain-text import can turn `hadn't` into `hadn&#x27;t`. Review displays both alike, so check the raw Front and Back fields in a disposable import before publishing. Avoid reimporting a changed first field to repair existing notes because it can affect duplicate matching.
