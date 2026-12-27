# Manage workflows

`anki-insights` opens `workflow.json` in the current directory. Git ignores the copy at the repository root. To keep another setup separate, give it its own file.

```bash
anki-insights --init --config study.json
anki-insights --config study.json --dry-run
anki-insights --config study.json --menu
```

**Keep `--config` on every command for that workflow.** Use `--output DIR` to separate reports when workflows share codes.

## Edit a workflow

```json
{
  "decks": {
    "fr": "Languages::French",
    "it": "Languages::Italian",
    "travel": {"name": "Travel Spanish", "profile": "es"}
  },
  "flip_pairs": [["fr", "it"]],
  "steps": ["duplicates", "fields", "export"],
  "word_lists": "lists.json",
  "aliases": {"archive": "Old notes"}
}
```

Only `decks` is required. Deck order controls maintenance order.

| Task | Change |
| --- | --- |
| Add or rename | Map a unique code to an exact Anki deck name. Codes start with a lowercase ASCII letter and allow lowercase letters, digits and underscores. `all` is reserved. |
| Remove | Delete the deck entry and its pair. Existing notes, tags and reports remain. |
| Reuse rules | A matching code selects its [profile](languages.md). Other codes use `plain`. Set `profile` explicitly to reuse rules across decks. |
| Pair decks | One partner per deck. Backs must already be in the partner language. Omit `flip_pairs` or use `[]` to disable. |
| Choose steps | `duplicates` updates tags, `fields` regenerates fields and `export` writes vocabulary. Omit `steps` for all three. `[]` allows only configured flips and requested comparisons. |
| Flip only | Use `aliases` or exact names with `--flip SOURCE TARGET`. |

A structured workflow stands alone. Legacy flat `--config` maps rename matching local decks and add other keys as flip-only aliases. Without a local workflow, a flat file selects just its own decks.

## Word lists

Save one UTF-8 file per deck, one entry per line. Map the deck codes in `lists.json`.

```json
{"fr": "french.txt", "it": "italian.txt", "travel": "spanish.txt"}
```

`word_lists` is relative to the workflow file. List paths are relative to the map. CLI paths start in the working directory.

- `--compare` needs a list for each selected deck. Override the map with `--word-lists FILE`.
- `--deck fr --compare-fr FILE` compares just French. Without `--deck fr`, other decks still undergo maintenance.
- Comparisons write `CODE_missing.txt` even with `export` off. Keep source lists outside the output directory.

## Five-deck example

[This example](../examples/five-decks.json) flips English ↔ Spanish before maintaining English, Spanish, Indonesian, Mandarin and Russian. It uses the [bundled lists](../word-lists.json). If you copy it to the repository root, change `../word-lists.json` to `word-lists.json`.

```bash
anki-insights --config examples/five-decks.json --compare --dry-run
```

## Check the results

- **Flips** use the original notes in both directions. The oldest valid source wins. Empty sides and existing fronts are skipped. Phrase matching ignores case, spacing, markup, sound markers and cloze hints. Accents, punctuation and order matter. Deleting a reverse note can cause the next run to recreate it.
- **New notes** keep formatting and media, start fresh schedules and inherit no tags. A single destination note type is reused. Empty or mixed decks use `Basic` or the profile fallback. The type needs one card template, `Front` first and `Back`.
- **Duplicates** are checked oldest first within each exact deck. `!DUPLICATED` means every front word appeared earlier. The tag is removed when a note introduces a word. Wordless fronts keep their current tag. Notes spanning decks are rejected.
- **After an error**, check Anki and preview again. A failed pair skips both decks while independent decks continue. Earlier batches can remain. The tool never deletes notes or creates backups.
