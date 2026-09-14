# Build your Indonesian deck around frequent words

Start with the frequent words your deck already covers, remove unnecessary
sentences, then add sentences for the missing words.

**The rule: fewer sentences, with exactly the same frequent words still covered.**
The `frequency-dedup` command checks this before changing any tags.

Follow the steps below in order. The examples use the deck **🇮🇩**, language **id**,
and sentence field **Front**. Replace the deck name if yours is different. If your
Indonesian sentence is in another field, add `--field "Expression"` (or its actual
name) to every command that reads the deck.

[Setup](#setup-once) · [Clean the deck](#1-prepare-your-frequency-list) ·
[Fill the gaps](#6-add-sentences-for-the-missing-words) ·
[Later maintenance](#7-maintain-the-deck-as-you-learn) ·
[Other tools](#other-tools) · [Troubleshooting](#if-something-goes-wrong)

## Setup once

Run these commands from the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[nlp]'
```

Indonesian needs no separate model download.

Open Anki with **AnkiConnect** installed before running commands that read or tag
notes. The default connection is `http://localhost:8765`.

Whenever you open a new terminal, return to the project folder and run:

```bash
source .venv/bin/activate
```

All paths below are relative to the project folder. Commands create output folders
as needed. The cleanup commands tag notes; they never delete or suspend them.

## 1. Prepare your frequency list

Put your original list here, with **one Indonesian word per line**, most frequent
first:

```text
data/indonesian/sources/frequent_words.txt
```

Import it:

```bash
anki-insights frequency-vocabulary data/indonesian/sources/frequent_words.txt --language id --normalization lemma --limit 3000
```

This creates `data/indonesian/vocabulary/id_frequent_words.txt` and its matching
`.analysis.json` file. Keep both files. The source stays unchanged.

`--limit 3000` keeps up to 3,000 distinct normalized entries. A shorter list stays
shorter; for example, your existing list has 2,981 entries. The importer preserves
list order—it does not sort by frequency counts.

**Only repeat this step when you change the frequency source or rebuild the
analysis.** If your file also contains ranks, counts, or translations, see
[other frequency-file formats](#other-frequency-file-formats) before importing.

## 2. Measure your starting coverage

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

The first command reads the sentences in Anki. The second compares the saved deck
vocabulary with your saved frequency list. Neither changes Anki.

The printed `coverage` tells you how much of the **word list** is represented in
your deck. It does not measure mastery or the percentage of Indonesian speech
you understand.

Keep `--normalization lemma` on both commands. This lets supported forms such as
`menjual` and `dijual` match `jual`, using the same rules as frequency cleanup.
A related root alone does not count as a match.

## 3. Preview the cleanup

```bash
anki-insights frequency-dedup --deck "🇮🇩" --language id --dry-run
```

**This writes a report without changing Anki tags.** It selects sentences that
cover frequent words, then removes sentences made unnecessary by other keepers.
New words outside the frequency list cannot justify keeping a sentence.

Look for these parts of the output:

| Output | Meaning |
| --- | --- |
| `kept` | Sentences to keep |
| `matched` | Sentences proposed for removal |
| `covered_before` / `covered_after` | Covered frequency entries before and after the proposed cleanup |
| `frequent_words` | Total entries in your imported frequency list |
| `coverage_verified=true` | The same entries remain covered—not just the same count |

The command compares the original and retained vocabulary against the **full
frequency list**. If any covered entry disappears, it stops before writing the
report or changing tags and names the lost entries.

For example, the verified saved snapshot went from **1,966 to 695 sentences**,
while retaining **1,256 of 2,981 entries (42.1%)**. Your current results may differ.

### Read the report

Open this CSV in a spreadsheet:

```text
data/indonesian/reports/frequency_selection.csv
```

| Column | What to look for |
| --- | --- |
| `text` | The sentence |
| `status` | `KEEP`, `FREQUENCY_DUPLICATE`, or `NO_FREQUENCY_FOUND` |
| `matched_frequent_words` | All frequency entries matched by this sentence |
| `new_frequent_words` | Coverage this keeper adds beyond earlier final keepers |
| `essential_frequent_words` | Entries no other final keeper covers |

Both non-`KEEP` statuses are removal candidates. Each final keeper has at least
one essential entry; removing it would lose coverage. This does not guarantee the
smallest possible deck or that the chosen sentences are the best examples.

**A covered word need not appear in the essential column.** For example,
`televisi` appears in two keepers, so neither is its only example. Use
`matched_frequent_words` to find every sentence covering it.

### What happens to Indonesian particles?

Words such as `di`, `yang`, `ini`, and `kok` do not drive the initial selection.
But their only remaining examples are kept if needed to preserve full coverage.
Ignored never means “allowed to disappear” in this command.

Usually, leave the defaults alone. Add `--ignore-word WORD` to deprioritize another
entry, or `--no-default-ignores` to give all entries equal initial priority.
Neither option disables the full-coverage check.

## 4. Tag and review the removal candidates

Once you have reviewed the preview, run:

```bash
anki-insights frequency-dedup --deck "🇮🇩" --language id
```

This recalculates the selection, checks coverage again, and tags the removal
candidates as **`frequency_duplicate`**. It also clears that tag from current
keepers, so rerunning refreshes the selection.

In Anki's browser, search:

```text
deck:"🇮🇩" tag:frequency_duplicate
```

Review those notes. To start with a smaller deck while keeping the originals,
move their cards to a separate deck such as **Indonesian archive**. Keep the
archive **outside 🇮🇩 and its subdecks**. You can delete the archived notes later
if you choose.

Tags belong to notes. If a note creates multiple cards, make sure all its cards
leave the working deck when you archive it. Anki's card count can differ from the
command's note count.

**Do not combine old tags into this cleanup search.** `token_duplicate`,
`lemma_duplicate`, and `no_frequency_found` come from different analyses.
Use the freshly generated `frequency_duplicate` selection for this workflow.

## 5. Check coverage after your changes in Anki

Refresh the saved vocabulary and missing-word report:

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

The total covered entries (`exact` + `lemma`) should match `covered_before` from
the cleanup run. The percentage should match step 2 if the frequency list and
selected deck were unchanged apart from cleanup.

The automatic check proves the proposed selection preserves the same words.
This refresh checks the deck you actually left in Anki. If coverage dropped,
restore the archived notes and check which notes you moved before continuing.

**Suspending cards does not remove them from these analyses.** Deck exports include
new, suspended, and buried cards, plus subdecks. Archive outside the selected deck
to measure only your smaller working deck.

## 6. Add sentences for the missing words

Start with:

```text
data/indonesian/vocabulary/id_missing_lemmas.txt
```

This groups missing forms by lemma, giving you a compact list of targets in
frequency order. Work through a manageable batch at a time. Choose a clear,
natural sentence for each target, then add it to your working deck in Anki.
The project finds the gaps; it does not generate these sentences automatically.

Use these files when a target needs a closer look:

| File in `data/indonesian/vocabulary/` | Purpose |
| --- | --- |
| `id_missing_words.txt` | All missing frequency entries, including related forms to review |
| `id_coverage.csv` | Every frequency entry and the evidence for its match |
| `id_frequent_words.txt` | Your complete imported target list |
| `id_deck_words.txt` | Words found in the last deck export |

In `id_coverage.csv`, **`exact` and `lemma` count as covered**.
`related` and `missing` still need attention. Related words are already included
in the missing-word file; do not count them twice.

After adding each batch, run:

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

The missing list should shrink. Keep refreshing both commands: `missing-words`
reads saved files, not the live deck. Do not reimport the frequency list unless
you changed it.

If you want to compact the expanded deck again, repeat steps 3–5. Otherwise, keep
studying and adding useful examples. Coverage means a matching form appears in
the deck; it does not mean you know every meaning or can recall the word.

## 7. Maintain the deck as you learn

Use **frequency-dedup** when you want the compact frequency-list foundation.
Use **regular dedup** later to review repetition across all vocabulary, including
words outside the frequency list.

Preview regular lemma dedup:

```bash
anki-insights dedup --deck "🇮🇩" --language id --normalization lemma --no-tag-duplicates
```

Open the CSV in `data/indonesian/reports/`. To apply its review tags:

```bash
anki-insights dedup --deck "🇮🇩" --language id --normalization lemma
```

| Anki tag | Meaning |
| --- | --- |
| `lemma_duplicate` | Adds no new lemma, form, or detected grammatical feature |
| `lemma_review` | Adds a form or grammatical feature worth reviewing |

These tags are refreshed on each tagging run. Review candidates for useful
meanings and contexts before removing them. Regular dedup does not run the
frequency-selection regression check. Repeat step 5 after changing the deck.

Regular dedup may keep far more sentences: an uncommon new word can justify
keeping one. Frequency cleanup only retains sentences needed for your target list.
Both compare vocabulary, not whether whole sentences have identical meanings.

## Other tools

### Flag sentences with no frequent-word match

```bash
anki-insights no-frequency-found --deck "🇮🇩" --language id --dry-run
```

Remove `--dry-run` to add `no_frequency_found` tags. This checks sentences
independently, so repeated frequent words can keep many sentences unflagged.
It uses default dedup tokenization, not the lemma coverage workflow above.
Ignored words cannot count as matches, and this command has no full-coverage
regression check. **It is not needed for the cleanup steps above.**

### Flag short or long sentences

```bash
anki-insights less-than-words 5 --deck "🇮🇩" --language id --dry-run
anki-insights over-words 12 --deck "🇮🇩" --language id --dry-run
```

Remove `--dry-run` to add `less_than_5_words` or `over_12_words`. Thresholds are
strict: exactly five words do not match `less-than-words 5`. Repeated words count
individually. These and `no_frequency_found` tags are additive; editing a sentence
does not automatically clear an old tag.

### Copy a deck with front and back swapped

```bash
anki-insights invert --source-deck "🇮🇩" --target-deck "🇦🇺"
```

This **creates notes** in the target deck using the `Basic` note type by default.
It tags copied sources `copied_source` and copies `copied_inverted`. It skips
already copied sources and blank fronts/backs. Backups and a progress journal go
to `data/shared/backups/`. There is no dry-run option for this command.
Use `--front-field`, `--back-field`, or `--model-name` if your notes differ.

## Other frequency-file formats

Choose the command matching your source. Use only the word column, so counts and
translations do not become vocabulary targets. Columns are numbered starting at 1.

For lines like `1 saya 987654`:

```bash
anki-insights frequency-vocabulary frequency.txt --language id --normalization lemma --word-column 2 --limit 3000
```

For tab-separated rank, word, count, with a header:

```bash
anki-insights frequency-vocabulary frequency.tsv --language id --normalization lemma --word-column 2 --delimiter tab --skip-lines 1 --limit 3000
```

For comma-separated word, count, without a header:

```bash
anki-insights frequency-vocabulary frequency.csv --language id --normalization lemma --word-column 1 --delimiter comma --limit 3000
```

Use UTF-8 text. Blank lines and comment lines starting with `#` are ignored.
The source must already be in frequency order. Import from the original source,
not the generated `id_frequent_words.txt` in the vocabulary folder.

## Other languages, decks, and folders

| Language | `--language` | Folder under `data/` |
| --- | --- | --- |
| Indonesian | `id` | `indonesian` |
| English | `en` | `english` |
| Mandarin | `zh` | `mandarin` |
| French | `fr` | `french` |
| Spanish | `es` | `spanish` |
| Japanese | `ja` | `japanese` |
| Vietnamese | `vi` | `vietnamese` |

English, French, and Spanish lemma workflows need their respective model:

```bash
python -m spacy download en_core_web_sm
python -m spacy download fr_core_news_sm
python -m spacy download es_core_news_sm
```

Install only the models for languages you use. Other languages use the dependencies
installed during setup. Matching is automated; inspect surprising matches in the
coverage CSV, particularly ambiguous meanings or word segmentation.

To measure several decks together, repeat `--deck` on the export:

```bash
anki-insights deck-vocabulary --deck "Indonesian" --deck "Indonesian extra" --language id --normalization lemma
```

Include all desired decks in that one command. Separate exports to the same
folder overwrite each other. `frequency-dedup` accepts one deck, including its
subdecks; compare it with an export of that same deck for consistent results.

Useful path options:

| Option | What it changes |
| --- | --- |
| `--output-dir PATH` on vocabulary commands | Folder containing the saved word lists; use the same folder for import, export, and comparison |
| `--output-dir PATH` on `frequency-dedup` | Folder to read the frequency inventory from |
| `--report-path PATH.csv` on `frequency-dedup` | Where to write the selection report |
| `--output-dir PATH` on regular `dedup` | Where to write its reports |
| `--anki-url URL` | AnkiConnect address for commands that connect to Anki |

Reports are replaced on reruns. Copy a report elsewhere if you want to keep it.
Give frequency selection a different `--report-path` for each deck when comparing
several decks. Refreshing a vocabulary inventory clears its old derived coverage
and missing-word reports; rerun `missing-words` to recreate them.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| `anki-insights` is not found | Activate `.venv` from the project folder. Run the setup install if needed. |
| Cannot connect to Anki | Open Anki and check that AnkiConnect is installed and enabled. |
| Missing sentence field | Use `--field` with the field containing Indonesian, consistently across commands. |
| Missing frequency file or lemma analysis | Repeat step 1, then steps 2–3. Keep the generated `.analysis.json` files. |
| Stale analysis or different normalization profiles | Regenerate the frequency and deck inventories with `--normalization lemma`, then compare again. Do this after NLP dependency updates too. |
| A coverage-regression error | No new report or tags were written. Keep your notes; inspect the named lost entries. |
| Tags only partly applied after a connection failure | Reconnect and rerun the tagging command to refresh the selection. |
| Coverage did not change after editing Anki | Run both commands in step 5; `missing-words` alone reads the old export. |
| Archived words still count | Keep the archive outside the selected deck and its subdecks. Suspension alone does not exclude notes. |

For all options, append `--help` to a command:

```bash
anki-insights --help
anki-insights frequency-dedup --help
```

## Python, if you prefer it

The same operations are available without the CLI:

```python
from anki_insights import (
    export_deck_vocabulary,
    export_lemma_coverage,
    run_frequency_selection,
)

preview = run_frequency_selection("🇮🇩", "id", dry_run=True)
print(preview.keep_ids, preview.redundant_ids)
assert preview.covered_words_before == preview.covered_words

export_deck_vocabulary("🇮🇩", "id", normalization="lemma")
coverage = export_lemma_coverage("id")
print(coverage.coverage_percent, coverage.missing_words)
```

For offline sentence selection, use
`select_frequency_sentences(notes, frequent_inventory, normalizer)`.
Other public helpers include `dedup_texts`, `dedup_lemmas`, `less_than_words`,
`over_words`, `import_frequency_vocabulary`, and `export_missing_words` (surface
comparison). Live adapters accept `client=` for a custom Anki connection.
See [the public API](../src/anki_insights/__init__.py),
[architecture](architecture.md), and [data folders](../data/README.md) for details.
