# Manage workflows

`anki-insights` opens `workflow.json` in the current directory. Git ignores the copy at the repository root. Check the workflow path in the menu or run `anki-insights --help` to see which file and flip pairs are active.

## Import an existing config

When there is no local `workflow.json`, run `anki-insights` in a terminal and enter the path to your config. If you already opened it with `anki-insights --config study.json --menu`, choose **6 · Save selected config as workflow.json**. For scripts, use this command.

```bash
anki-insights --config study.json --save-default
```

Import validates the config and creates an independent copy without contacting Anki or replacing an existing file. It preserves deck order, profiles, aliases, steps and flip pairs. Relative `word_lists` paths are adjusted to keep using the same map. A flat map of deck codes to names becomes the `decks` section with automatic flipping off.

Run `anki-insights --dry-run` to preview the saved workflow. Later edits to the source config won't change the local copy. To stop automatic flips after an import, remove `flip_pairs` from the local `workflow.json` or set it to `[]`. Restart any open menu to load the change. Existing reverse notes remain in Anki.

## Use a separate workflow

To keep another setup separate, give it its own file. Skip the first command if the file already exists.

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
  "steps": ["update_duplicate_tags", "regenerate_note_fields", "export_vocabulary"],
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
| Choose steps | List the [maintenance steps](#maintenance-steps) to run on each selected deck. |
| Flip only | Use `aliases` or exact names with `--flip SOURCE TARGET`. |

A structured workflow stands alone. Legacy flat `--config` maps rename matching local decks and add other keys as flip-only aliases. Without a local workflow, a flat file selects just its own decks.

## Maintenance steps

`steps` selects which actions run. Their order in the array has no effect. Omit `steps` to run the first three defaults. Set `"steps": []` to disable maintenance while keeping configured flips and requested comparisons available. See [all features](../README.md#all-features) for the other controls.

| Step | Previous name | Effect |
| --- | --- | --- |
| `update_duplicate_tags` | `duplicates` | Checks notes oldest first. Adds or removes `!DUPLICATED` based on whether the front introduces any new words in the deck. A wordless front keeps its current tag. |
| `regenerate_note_fields` | `fields` | Recomputes fields defined by the deck's profile from `Front`. Among bundled profiles, only Mandarin generates a field, `Pinyin`. A run can overwrite manual readings and clear values when conversion fails. |
| `export_vocabulary` | `export` | Saves sorted, unique written forms from note fronts in `vocabulary/CODE_words.txt`. A new export replaces the previous report. |
| `minimize_frequent_word_deck` | — | [Selects notes for frequent-word coverage](frequent-words.md) and tags overflow. Requires a list per selected deck. Use this in place of `update_duplicate_tags`. |

Older configs still work. Importing one with `--save-default` writes the current names to the local copy. Use each action only once.

To keep your own Pinyin readings while still updating tags and exporting vocabulary, use this setting.

```json
{
  "steps": ["update_duplicate_tags", "export_vocabulary"]
}
```

## Word lists

Save one UTF-8 file per deck, one entry per line. Map the deck codes in `lists.json`.

```json
{"fr": "french.txt", "it": "italian.txt", "travel": "spanish.txt"}
```

`word_lists` is relative to the workflow file. List paths are relative to the map. CLI paths start in the working directory.

- Each of `--compare` and `--minimize` needs a list for each selected deck. Override the map with `--word-lists FILE`.
- `--deck fr --compare-fr FILE` compares just French. Without `--deck fr`, other decks still undergo maintenance.
- Comparisons write `CODE_missing.txt` even with `export_vocabulary` off. Keep source lists outside the output directory.

## Five-deck example

[This example](../examples/five-decks.json) maintains English, Spanish, Indonesian, Mandarin and Russian with automatic flipping off. It uses the [bundled lists](../word-lists.json). Preview it first, then save it as your local workflow if the deck names match your collection.

```bash
anki-insights --config examples/five-decks.json --compare --dry-run
anki-insights --config examples/five-decks.json --save-default
```

## Check the results

- **Flips** use the original notes in both directions. The oldest valid source wins. Empty sides and existing fronts are skipped. Phrase matching ignores case, spacing, markup, sound markers and cloze hints. Accents, punctuation and order matter. Deleting a reverse note can cause the next run to recreate it.
- **New notes** keep formatting and media, start fresh schedules and inherit no tags. A single destination note type is reused. Empty or mixed decks use `Basic` or the profile fallback. The type needs one card template, `Front` first and `Back`.
- **Duplicates** are checked oldest first within each exact deck. `!DUPLICATED` means every front word appeared earlier. The tag is removed when a note introduces a word. Wordless fronts keep their current tag. Notes spanning decks are rejected.
- **After an error**, check Anki and preview again. A failed pair skips both decks while independent decks continue. Earlier batches can remain. The tool never deletes notes or creates backups.
