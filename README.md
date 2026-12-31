# Anki Insights

Maintain Anki vocabulary decks, create missing reverse cards and check vocabulary coverage. [First setup](#first-setup) · [All features](#all-features) · [Edit workflows](docs/workflows.md) · [Maintain the code](docs/extending.md)

## Foundation decks

Import [Australian English → Spanish](data/english/decks/en-AU-to-es/foundation.tsv) into Anki as a tab-separated text file. Its headers specify the 🇦🇺 deck, Basic note type, Front and Back fields and the `foundation` tag.

Leave **Allow HTML in fields** enabled for this file. The `#html:true` header keeps apostrophes in contractions such as `hadn't` readable in the AnkiDroid editor. Plain-text import can store `hadn&#x27;t` even though the review screen displays the word correctly.

The 1,721 pairs cover all 3,065 [foundation targets](data/english/sources/frequent_words.txt). You can [verify the import offline](docs/extending.md#verify-changes) before changing any cards. The source archive includes the decks, word lists and review guide. The wheel installs the CLI and its runtime data.

English comparisons use the [Australian English 10,000](data/english/sources/australian_10000.txt), which combines the foundation with [6,935 advanced targets](data/english/sources/advanced_words.txt). With Anki open, run `anki-insights --deck en --compare --dry-run` to see coverage. The [comparison-only workflow](docs/languages.md#english-comparisons) saves the missing words without changing Anki.

## Advanced Australian English

After the foundation, import [advanced.tsv](data/english/decks/en-AU-to-es/advanced.tsv) for all published advanced cards. If you already have earlier batches, import only the [new batches](data/english/decks/en-AU-to-es/advanced-batches/). Both options use the same 🇦🇺 deck and the `advanced` tag. Leave **Allow HTML in fields** enabled.

The 1,721 foundation pairs and 5,609 advanced pairs cover **10,000 of 10,000** targets in the [offline audit](docs/advanced.md). The foundation already covers 159 advanced targets. The table counts a target the first time it appears, including recognised inflections.

| Import | Pairs | New targets | Total covered |
| --- | ---: | ---: | ---: |
| [Foundation](data/english/decks/en-AU-to-es/foundation.tsv) | 1,721 | 3,224 | 3,224 |
| [Batch 1](data/english/decks/en-AU-to-es/advanced-batches/batch-01.tsv) | 1,318 | 2,132 | 5,356 |
| [Batch 2](data/english/decks/en-AU-to-es/advanced-batches/batch-02.tsv) | 1,771 | 2,037 | 7,393 |
| [Batch 3](data/english/decks/en-AU-to-es/advanced-batches/batch-03.tsv) | 1,917 | 2,004 | 9,397 |
| [Batch 4](data/english/decks/en-AU-to-es/advanced-batches/batch-04.tsv) | 603 | 603 | 10,000 |

Each language keeps its word lists in `data/<language>/sources/` and its finished decks in `data/<language>/decks/<front>-to-<back>/foundation.tsv`. The folder name gives the study direction. Git tracks revisions to the same file. Reports, backups and review history stay local under `vocabulary/`.

## Daily use

Open Anki with AnkiConnect enabled. From the project directory, run `.venv/bin/anki-insights`.

To write and review the sentences themselves, see [How to create a natural minimal deck from a frequency list](skills/how-to-create-natural-minimal-deck-from-freq-list/SKILL.md). The guide includes an offline draft check and examples for Australian English, Spanish and Indonesian.

**Preview first.** Choose **2** to preview or **1** to apply your workflow. CLI maintenance and flips apply immediately when you remove `--dry-run`. Use your deck codes and activate the environment once per terminal.

```bash
source .venv/bin/activate
anki-insights --minimize --dry-run          # Preview frequent-word selection only
anki-insights --compare --dry-run           # Full run with word lists
anki-insights --deck ru --compare --dry-run # Russian only, no flips
anki-insights --flip en es --dry-run        # English → Spanish only
```

## All features

The first three rows describe the [default maintenance steps in workflow.json](docs/workflows.md#maintenance-steps). Omit `steps` to enable all three or use `"steps": []` to disable them. Reverse notes and word-list comparisons have separate controls.

| Feature | How to use it | What happens |
| --- | --- | --- |
| Update duplicate tags | `update_duplicate_tags` | Counts [priority tags](docs/workflows.md#priority-tags) first. Marks an ordinary note `!DUPLICATED` only when all its written words are already covered. |
| Regenerate note fields | `regenerate_note_fields` | Rebuilds Mandarin `Pinyin` from `Front`, skipping enabled foundation notes. This can replace manual edits or clear a value if generation fails. Other bundled profiles skip this step. |
| Export vocabulary | `export_vocabulary` | Writes unique words from note fronts to `CODE_words.txt`, one per line. |
| [Minimize a frequent-word deck](docs/frequent-words.md) | `--minimize` or `minimize_frequent_word_deck` | Matches individual words against the list and tags unnecessary notes `freq_word_overflow`. The CLI flag skips flips and all other steps. |
| Pair decks | `"flip_pairs": [["en", "es"]]` | Creates missing reverse notes in both directions before maintenance on all-deck runs. |
| Run the workflow | Menu **1** or `--deck all` | Applies configured pairs and maintenance to all decks. |
| Preview changes | Menu **2** or `--dry-run` | Shows planned changes without writing notes, tags or reports. Combine the flag with comparisons or a one-way flip. |
| Find missing words | Menu **3** or `--compare` | Runs the workflow and writes `CODE_missing.txt` for each selected deck using [language-specific matching](docs/languages.md). |
| Choose word lists | `word_lists` or `--compare --word-lists FILE` | Uses a JSON map of deck codes to [word lists](docs/workflows.md#word-lists). The CLI file overrides the configured map for one run. |
| Compare one list | `--compare-CODE FILE` | Compares that deck with a text file. Add `--deck CODE` to skip other decks and automatic flips. |
| Create reverse notes one way | Menu **4** or `--flip SOURCE TARGET` | Copies missing reversed notes without running maintenance. Use deck codes, `aliases` or exact names. Only the menu asks for confirmation. |
| Run one deck | `--deck CODE` | Limits maintenance and comparisons to one deck and skips automatic flips. |
| Choose a report folder | `--output DIR` | Writes vocabulary, selection and missing-word reports under `DIR`. The default is `vocabulary/`. |
| Set deck names and rules | `decks`, `name`, `profile` | Maps codes to Anki decks and selects [language profiles](docs/languages.md) for segmentation, comparisons and field generation. |
| Create a workflow from Anki | `--init` | Prompts for decks and profiles. Add `--config FILE` to choose a new destination. |
| Import an existing workflow | Menu **6** or `--config FILE --save-default` | Creates a local `workflow.json` without changing Anki. Menu **6** appears when a config is selected and no local workflow exists. |
| Use another workflow | `--config FILE` | Selects a file for this invocation. Add `--menu` to open the menu or `--dry-run` to preview. |
| Inspect available options | `--help` | Shows the configured actions, deck codes, comparison flags and supported maintenance steps. |

## First setup

Use Python 3.10+ and notes with `Front` and `Back`. Mandarin field generation also needs `Pinyin`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

**Already have a config?** Run `anki-insights` in a terminal and enter its path when prompted. You can also [import it](docs/workflows.md#import-an-existing-config) in one command.

```bash
anki-insights --config path/to/study.json --save-default
```

This creates `workflow.json` in the current directory and preserves any configured flips. It leaves Anki and existing files untouched. Skip setup if you already have `workflow.json`.

**Starting from scratch?** Run `anki-insights --init`, choose decks and profiles, then press Enter to save. Automatic flipping starts off.

Install [optional language tools](docs/languages.md) before previewing. For all five bundled profiles, run `python -m pip install -e '.[en,es,ru,zh]'`.

## Routine maintenance

1. Edit [decks, pairs or steps](docs/workflows.md) in `workflow.json`. Keep a backup of this local file.
2. After dependency changes, repeat the install command with your chosen extras.
3. Check `anki-insights --help`, then `anki-insights --dry-run`. Add `--compare` to check lists too.

The [five-deck example](docs/workflows.md#five-deck-example) is available to preview or import.
