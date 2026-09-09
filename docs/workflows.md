# English and Mandarin workflows

## Maintain English

Start with a report and inspect repeated wording, long prompts, and missing translations. With `en_core_web_sm`, the tokenizer uses lemmas and drops punctuation, numbers, and whitespace; without the model, it uses lowercase surface words and warns. Changing model availability changes token sets, so keep the same environment for comparable runs.

Deduplication is useful for finding prompts that introduce no additional vocabulary. Review their meaning and grammar before deciding whether they remain useful practice. `dedup --tag-duplicates` adds a tag; it never deletes notes or removes old duplicate tags. Use `--duplicate-tag` to customize it. Repeated-text groups in the HTML/JSON audit are a separate, case-insensitive visible-text check.

## Learn Mandarin

Mandarin tokenization uses jieba segmentation and, by default, OpenCC traditional-to-simplified conversion. It extracts Chinese words and ignores Latin-only pinyin, translations, and standalone numbers. Pinyin-only fronts therefore yield no Chinese tokens. Select your Hanzi field with `--field` rather than the pinyin or translation field.

The audit removes sound references, cloze markers, and script/style content; HTML block boundaries remain word boundaries. It flags missing visible prompts/translations and looks across all fields for `[sound:...]` or `<audio` markup. An audio flag checks markup presence, not whether a file exists or audio is correct. Mandarin length checks count segmented occurrences, including repeated words, rather than unique vocabulary.

## Compare candidate material and plan a sequence

First export a reference collection using `anki-insights snapshot --deck "Mandarin"`. Then use the printed snapshot path:

```bash
anki-insights analyze --input candidates.json --reference backup/export_TIMESTAMP/snapshot.json \
  --language zh --output-dir reports/candidates
anki-insights plan --input candidates.json --reference backup/export_TIMESTAMP/snapshot.json \
  --language zh --max-new 2 --limit 10 --output reports/study-plan.json
```

A reference represents vocabulary you choose to treat as familiar. The planner selects prompts with one to `--max-new` unseen tokens, favoring fewer new tokens and then shorter text; ties preserve input order. After each selection, its tokens become available to later prompts. Candidates with no new tokens, missing translations, or too many new tokens are left unselected. A short or empty plan can be the correct result; inspect the candidate report before increasing the limit.

This sequence is a vocabulary heuristic. It does not estimate CEFR/HSK levels, retention, actual mastery, or Anki due dates, and it does not reschedule cards.

## Practice production

```bash
anki-insights invert --source-deck "English" --target-deck "English production"
anki-insights invert --source-deck "English" --target-deck "English production" --apply
```

The preview reports eligible notes. Applied inversion exchanges configured front/back fields, uses the selected note type, and tags successful source and target notes. Source notes with the configured source tag are excluded on subsequent runs. Only the two selected fields are copied; arbitrary extra fields and scheduling are not copied. Source and target decks/field names must differ.

Source snapshots precede writes. `created_notes.json` records the source IDs and returned target IDs before tagging, which helps inspect partial runs. If a connection fails during a write, inspect the collection and journal before retrying; writes are not transactional and the remote operation may have completed.

## Review overly long notes

```bash
anki-insights prune --deck "Mandarin" --language zh --max-words 15
```

This prints IDs, offending fields, lengths, and text. `--apply` deletes selected notes and **all** cards belonging to them, including cards outside the searched deck. A note-content snapshot must succeed first. `--dry-run` always forces preview, even if `--apply` is also present. Use Anki's collection backup for restoration of media, scheduling, and history; JSON snapshots are not complete collection backups.
