# Three-language medallion warehouse

This repository application depends on the separate `anki-insights` library. Run
commands from the repository root; dbt models live in `warehouse/dbt/`.

In the Chinese three-deck workflow, **normalized hanzi is the sole phrase key**.
Every phrase must have one Mandarin, one English, and one Indonesian note, with
matching existing tags. Multiple notes with the same normalized hanzi fail, even
if their text is identical. The separate [Indonesian-to-English workflow](#indonesian-to-english-sync)
matches Indonesian sources and English inversions by their shared Sequence.

## Automatic three-way sync

With Anki and AnkiConnect running, use:

```bash
pip install -e . -e ./warehouse
anki-warehouse sync --dry-run
anki-warehouse sync
```

`sync`, `load`, and `check` discover the language subdecks under the Chinese
superdeck:

```text
🇨🇳
  🇨🇳::🇦🇺    English / Lang
  🇨🇳::🇨🇳    Mandarin / 中文
  🇨🇳::🇮🇩    Indonesian / Lang
```

Each language includes its own further subdecks. The Chinese parent is a container;
Mandarin notes are read from `🇨🇳::🇨🇳`. This hierarchy takes precedence over old
standalone `🇦🇺` and `🇮🇩` roots. Named decks such as
`Learning::🇨🇳 Chinese::🇨🇳 Mandarin` are also supported, as is the legacy layout
with three separate flag roots. Explicit `--mandarin-deck`, `--indonesian-deck`,
and `--english-deck` options resolve ambiguous roots. Missing or overlapping
language roots fail before writeback.

The note-type contract is strict: **Mandarin uses `中文`; Indonesian and English
use `Lang`**. Existing notes and model field names are validated before writing.
Field names are matched case-insensitively, but the original Anki spelling is
used in requests. Models, templates, decks, and review schedules are not replaced.

| Deck / note type | Front | Pinyin | Back | English / Hanzi |
| --- | --- | --- | --- | --- |
| Mandarin / `中文` | Authoritative hanzi | Generated from Front | Authoritative Indonesian | Authoritative English |
| Indonesian / `Lang` | Mandarin Back | — | Mandarin English | Hanzi = Mandarin Front |
| English / `Lang` | Mandarin English | — | Mandarin Back | Hanzi = Mandarin Front |

Every run saves the live snapshot to `data/bronze/anki/live.json` and
`bronze.anki_notes` in DuckDB. It plans all changes, saves the original values and
plan under `data/shared/backups/sync_<timestamp>_<id>/`, rechecks Anki, writes only
changed values, and reads them back to verify the result. Successful writes refresh
bronze, then run the existing dbt quality audit and issue-tag synchronization.
No manual export or import is needed. `anki-warehouse load` refreshes bronze alone.

Missing counterparts are created as `Lang`. Existing counterparts retain their
note IDs and receive the exact Mandarin-derived field values and tag set, including
`token_duplicate`. Translation-only user tags are removed to maintain equality.
Quality diagnostic tags are excluded from inheritance and refreshed by the audit.
Raw HTML is copied intact; normalization is used only to identify the hanzi anchor.
Different hanzi may share a translated Front and still receive separate notes.

Duplicate normalized hanzi, missing anchors, blank Mandarin translations, wrong
note types, and pronunciation failures block field updates, model changes, and
translation creation. Sync still refreshes note-level diagnostic and vocabulary
duplicate tags, using the same snapshot/freshness/verification checks. No translations
are invented. A dry run previews these tags without writing them.
Translation notes without a Mandarin anchor have their sequence cleared and are
left for the quality audit to flag.
A rerun reconciles partial writes without recreating counterparts that now exist.
AnkiConnect does not provide a transaction: interrupted or concurrent external edits
can leave a partial update, reported as failure. Avoid editing these decks during sync.
Shared process locks cover the complete `sync`, `load`, and `check` commands,
including sync's final audit. A competing command fails before accessing Anki if
it shares the database, bronze output, dbt project, or report directory. Library
entry points use the same locks. Identical tag changes and missing-note creations
use AnkiConnect batches. Successful creation IDs are saved after each response,
including successful notes in a partly refused batch. A rerun rescans Hanzi before
creating anything else, even when a timeout prevented receipt of the response.
Sync validates the dbt project/profile files and report/database path conflicts
before connecting to Anki.

### Diagnostics and automatic deduplication

Each sync runs the library's `Deduplicator` with Jieba on Mandarin Front values,
oldest note first, using the same creation order as Sequence. Notes adding no new
vocabulary receive `token_duplicate`; that tag is removed when they add vocabulary
again. A vocabulary duplicate is not necessarily a duplicate sentence or Hanzi key.
The computed state is inherited by counterparts with a unique Mandarin anchor.
`dedup.csv` in the run's backup directory records words and newly covered words.

Before changing fields, sync checks all notes and attempts all readable Mandarin
pronunciations. Blocking messages lead with normalized Hanzi, the language, and the
specific field or problem. Wrong-type notes receive `wrong_note_type` even when
their fields differ from the expected model; their fields are never repurposed.
For example:

```text
Cannot synchronize fields:
- Hanzi '我妈妈' (Mandarin, 中文): missing Back (Indonesian); this field must be filled.
- Hanzi '我妈妈' (Mandarin, 中文): missing English; this field must be filled.
Hanzi '我妈妈' (Mandarin, 中文): vocabulary duplicate (token_duplicate); all words are already covered.
```

These notes receive issue-specific tags under `anki_insights::quality::`, such as
`missing_back`, `missing_english_field`, `missing_pinyin`, `missing_hanzi`,
`duplicate_mandarin`, `wrong_note_type`, and `pinyin_error`. Sync clears resolved
note-level flags on rerun, even when another note still blocks field synchronization.
Other user tags are preserved during this diagnostic-only pass. Fix the highlighted
fields and rerun; the command keeps exit code 1 while field synchronization is blocked.

Connection errors, an invalid model schema, or a changed snapshot stop writes when
the notes cannot safely be inspected or targeted. Those are run-level errors, not
content flags assigned to an arbitrary card.

### Shared sequence number

Every sync ranks the Mandarin notes by Anki creation order (ascending note ID),
then assigns `Sequence` values `000001`, `000002`, … . The corresponding Indonesian
and English notes receive the same value. Hanzi remains the business key: sequence
values are never used to match notes or decide whether a counterpart exists.
The zero padding makes text sorting follow numeric order; the minimum width is six
digits, and it expands if needed.

The first sync appends `Sequence` to both `中文` and `Lang` automatically after
validating and backing up the plan. A dry run only previews these field additions.
Existing field order, templates, review history, and due dates are preserved.
A note-type field is shared by every note using that type, but only notes in the
three selected decks receive values from this sync.

Deleting a Mandarin note closes the gap on the next sync. Its remaining translations
have `Sequence` cleared and are flagged as missing their Mandarin parent. Deleting
only a translation recreates it with its parent's number. These are regenerable
reference numbers, not permanent IDs; Anki's internal IDs stay unchanged.

Search Anki's browser for `Sequence:000042` to find the matching notes. To sort
all three decks by this field in the browser, choose **Fields → Sequence → Sort by
this field in the browser** for `中文` and `Lang`, then sort the **Sort Field** column
ascending ([Anki field settings](https://docs.ankiweb.net/editing#customizing-fields)).
Numbering is automatic; this browser display preference is independent of review scheduling.

The raw string is retained in bronze and silver. Gold exposes `sequence` and its
numeric form `sequence_number`, so reports can use `order by sequence_number`.
The quality audit flags `sequence_mismatch` when corresponding notes disagree.
Old offline snapshots without this field remain supported.

### Numbered pinyin

Pinyin uses the **same ordered Jieba segmentation** as the Mandarin vocabulary
parser, then [pypinyin](https://pypinyin.readthedocs.io/zh-cn/master/api.html) with
`TONE3`, spoken tone changes enabled, and the companion
[expanded phrase dictionary](https://github.com/mozillazg/pypinyin-dict).
It reads visible Front text, strips media/HTML and cloze hints, and preserves
character order and repetitions. Existing Pinyin is regenerated when output differs.
Output is lowercase with spaced numbered syllables: `ni2 hao3`, `yi4 bei1`,
`bu2 shi4`; neutral tones use `5`, and ü is written as `v`.
Punctuation and non-Chinese text are retained.

Word-level tone changes are followed by adjacent third-tone and 一/不 rules across
Jieba boundaries; punctuation and whitespace break the sequence. Ordinals and
number sequences retain 一 as `yi1`; A一A and A不A use a neutral middle tone.
Spoken-tone handling still depends on word boundaries and phrase readings. Names,
polyphonic characters, and sentence prosody can still require review: deterministic
text conversion cannot guarantee every pronunciation. Review the saved plan when
introducing unfamiliar phrases. The generic `dedup` command also remains available for standalone vocabulary
analysis; warehouse sync now invokes the same analysis automatically.

`--dry-run` saves bronze, the original values, and the plan without changing Anki.
Backups include `before.json`, `plan.json`, acknowledged `created.json` IDs when
applicable, and `after.json` on success; a write failure produces `error.json`.
The JSON snapshots preserve field values and note IDs for recovery but are not a
full Anki collection backup. Override paths with `--bronze-dir`, `--backup-dir`,
`--database`, `--project-dir`, and `--output-dir`.

## Indonesian-to-English sync

Use `sync-indonesian` to learn Indonesian from English in a separate superdeck:

```text
🇮🇩              Indonesian source notes / Lang::Indonesian
  🇮🇩::🇦🇺        English inversions / Lang::Indonesian
```

Both decks use the existing note type `Lang::Indonesian`, with exactly the fields
`Front`, `Back`, and `Sequence`. Create source notes directly in the Indonesian
parent: Front contains Indonesian and Back contains its English translation.
Front and Back must contain readable text; markup, whitespace, or a media reference
alone does not count. The command diagnoses unsupported note types or fields with
visible quality tags and does not add fields or replace note types.

```bash
anki-warehouse sync-indonesian --dry-run
anki-warehouse sync-indonesian
```

The command performs these steps in one planned run:

1. Recompute Indonesian vocabulary coverage from source Front values with the
   expected type and fields, oldest note first. Refresh `token_duplicate` without
   deleting notes; a vocabulary duplicate alone remains eligible for inversion.
2. Match existing source/English notes by their shared Sequence, then regenerate
   `000001`, `000002`, … in source creation order and move each pair together.
   Sequence is machine-maintained; leave it for sync to generate. Duplicate or
   ambiguous keys retain their numbers for review, and other groups avoid those
   occupied values. The minimum width is six digits.
3. Synchronize each safe English counterpart with Front = source Back,
   Back = source Front, and the same Sequence. Preserve original HTML and existing
   English note IDs. Missing text tags the source and keeps its counterpart's
   Front/Back while still allowing their shared number to move together.

| Note | Front | Back | Sequence |
| --- | --- | --- | --- |
| Source in `🇮🇩` | Saya membaca buku. | I read a book. | `000001` |
| English in `🇮🇩::🇦🇺` | I read a book. | Saya membaca buku. | `000001` |

The source search matches **only the exact parent deck** and excludes every
descendant. The English search includes `🇮🇩::🇦🇺` and its descendants. This
prevents English inversions from entering Indonesian deduplication. The Indonesian
deck under Chinese, `🇨🇳::🇮🇩`, continues to belong to the Hanzi workflow and uses
`Lang`; it is independent of this new `🇮🇩` parent.

**Sequence is the business key.** Sync binds the existing numbers before
renumbering either side. Editing source Front/Back updates its English counterpart
in place. Deleting a source clears its English note's Sequence and closes gaps in
surviving pairs, preserving their note IDs and review history. Deleting an English
counterpart recreates only that missing inverse. Identical Front/Back text can
belong to separate records when their Sequence keys differ.

When a side has no usable number, an existing English note can be adopted through
a unique reversed Front/Back pair. Comparison extracts visible HTML text,
normalizes Unicode to NFC, and collapses whitespace while retaining case and
punctuation. Two populated, different Sequence values are different records.
Ambiguous initialization matches and duplicate numbers flag the affected group
while other sources synchronize. Numbers use positive ASCII digits; padding is
normalized, so `1` and `000001` identify the same key.

English notes carry user and quality tags. No source-note link tag is created;
sync removes legacy `anki_insights::indonesian::source::*` tags and their resolved
link diagnostics. Existing notes preserve user tags and review history, and
`token_duplicate` is mirrored from their matched source. An English counterpart
whose source has missing text receives
`anki_insights::indonesian::quality::invalid_source` and keeps Front/Back. An orphan
keeps its content, has Sequence cleared when its schema permits, and receives
`anki_insights::indonesian::quality::missing_source`. Wrong-type or wrong-schema
notes receive tags only.

All source text, model schemas, and Sequence keys are inspected before writes. Content
issues and orphans are reported with **exit code 0**, while safe inversions still
progress. An empty source deck is valid. A dry run writes local artifacts and
previews field and tag changes without changing Anki. Connection errors, malformed
responses, overlapping source/target note IDs, invalid deck configuration, a changed
snapshot, or failed write verification remain fatal errors. Plans are checked
against a fresh live snapshot before application, and writes are verified afterwards.

### Visible Indonesian quality tags

Search Anki's browser for `tag:anki_insights::indonesian::quality::*` to review
the notes needing attention. All tags below use the prefix
`anki_insights::indonesian::quality::`:

| Suffix | What needs correction |
| --- | --- |
| `wrong_note_type` | Use `Lang::Indonesian`; the existing type and fields are preserved. |
| `wrong_schema` | The note/model must have exactly Front, Back, and Sequence. |
| `missing_front`, `missing_back` | Fill the readable field; source Front is Indonesian and source Back is English. |
| `duplicate_sequence` | Multiple notes in one deck share a Sequence key; the ambiguous group is preserved. |
| `sequence_conflict` | An interrupted numbering move conflicts with the current fields, deck, or number. |
| `ambiguous_counterpart` | Multiple or conflicting English candidates prevent a unique match. |
| `invalid_source` | This English note's existing source needs correction before field sync. |
| `invalid_counterpart` | This source's existing English counterpart cannot safely synchronize. |
| `missing_source` | The English note has no live matching source. |

For example, search `tag:anki_insights::indonesian::quality::missing_back` to find
Indonesian notes needing an English translation. Fix the note and rerun the same
command: known issue tags are recomputed and resolved tags are removed. User tags
and unknown quality tags are preserved. `token_duplicate` describes vocabulary
coverage and alone does not prevent inversion.

The summary distinguishes the total `sources` from `skipped` source inversions.
`issues` counts note-ID/issue-code pairs; `flagged` counts distinct notes with
issues. A note can therefore contribute several issues while being flagged once.
`orphans` counts English notes without a live source. Review the saved plan for
the affected note IDs and proposed changes.

Each inspected run writes its snapshot and plan under
`data/shared/backups/indonesian_sync_<timestamp>_<id>/` as `before.json` and
`plan.json`, alongside the vocabulary report `dedup.csv` and issue report `issues.csv`.
Applied runs journal acknowledged creation IDs in `created.json` and save
`after.json` on success; a write failure produces `error.json`.
Before content updates or creation, sync establishes a shared working Sequence.
A temporary `.indonesian_sequence_<workflow-id>.json` journal in the backup
directory records numbering moves. A retry finishes pending moves before matching
keys again, including after source edits or deletions. Use the same `--backup-dir`
when recovering; the journal is removed after verified completion. Dry runs
preview pending recovery without changing Anki or the journal. AnkiConnect writes
are not transactional, so a reported failure may leave a partial update.
The snapshots preserve note values and IDs but are not full collection backups.

Custom paths and server address are explicit:

```bash
anki-warehouse sync-indonesian \
  --source-deck 'Learning::🇮🇩' \
  --english-deck 'Learning::🇮🇩::🇦🇺' \
  --backup-dir data/shared/backups \
  --anki-url http://localhost:8765 \
  --dry-run
```

This command operates directly through AnkiConnect and its own backup files.
It does not write the Chinese warehouse database, replace bronze snapshots, or
run the Chinese dbt audit.

## Run the checks and flag notes in Anki

From the repository root, with Anki and AnkiConnect running:

```bash
source .venv/bin/activate
pip install -e . -e ./warehouse
anki-warehouse check
```

This command reads all three live decks, replaces the bronze snapshot, builds
silver/gold, runs every dbt test, and applies the issue tags from `gold.note_flags`.
Anki tags belong to notes, so all cards generated by a flagged note show its tags.
It verifies live content and deck membership again before writing, then verifies
the result. A note ID supplies AnkiConnect's writeback handle and creation order
for sequence numbering; it never participates in translation matching or
business-key tests.

Mandarin is authoritative for `token_duplicate`. `sync` recomputes it automatically.
The audit-only `anki-warehouse check` command copies that tag to every English/Indonesian note with
the same normalized hanzi and removes the copied tag when Mandarin no longer has
it. It never changes Mandarin's dedup tag. The `dedup` command also clears resolved
duplicate tags on notes it now keeps. Preview the synchronization with `--dry-run`.
This works without deleting, suspending, or excluding any notes from the audit.

`--dry-run` performs the live audit and writes local reports without changing Anki.
`--mandarin-deck`, `--english-deck`, and `--indonesian-deck` override automatically
discovered `🇨🇳::🇨🇳`, `🇨🇳::🇦🇺`, and `🇨🇳::🇮🇩` roots. Further subdecks are included. A note shared between language
decks is rejected because its tags cannot be managed independently.

Exit code **1** means unresolved data-quality failures, even if their flags were
successfully applied. Correct the notes, then rerun the command to remove resolved
flags. Database/model/test execution errors abort writeback. A changed live
snapshot also aborts writeback; rerun to audit the new state. Tag updates use
AnkiConnect batches and are not one transaction; an interrupted run is safe to rerun.

## Lineage and layout

```text
data/
  bronze/anki/             automatic live snapshot and optional offline exports
    live.json               latest live fields, tags and note IDs (ignored by Git)
    mandarin.txt
    english.txt
    indonesian.txt
  shared/backups/sync_*/   original values, plan, write receipts and verification
  warehouse/anki.duckdb    database containing bronze, silver, gold schemas
  gold/                   generated outputs, excluded from Git
    quality_issues.csv
    flagged_decks/        full export copies with refreshed issue tags

warehouse/dbt/
  models/
    bronze/               brz_* raw-source models
    silver/               slv_* normalization and per-language models
    gold/                 gld_* matches, audits, and tag actions
  tests/gold/             tests returning the same issue rows used for tags
  macros/                 schema naming

warehouse/src/anki_warehouse/
  bronze.py               flag discovery, live/optional TXT ingestion, raw snapshot
  sync.py                 strict 中文/Lang mapping, planning and verified writeback
  preflight.py            Hanzi diagnostics and shared vocabulary deduplication
  locking.py              shared process locks for warehouse data and reports
  normalization.py        pure hanzi/text/tag normalization
  quality.py              build, test, reports, verified tag synchronization

tests/warehouse/           ingestion, normalization, dbt, and writeback tests
```

```mermaid
flowchart LR
  TXT[Bronze TXT exports] --> RAW[bronze.anki_notes]
  ANKI[Live Anki decks] --> SYNC[Hanzi-anchored sync and pinyin]
  SYNC --> ANKI
  SYNC --> RAW
  RAW --> BRZ[bronze.notes]
  BRZ --> SLV[silver.notes]
  SLV --> LANG[Silver language views]
  SLV --> COVER[gold.phrase_coverage]
  LANG --> MATCH[gold.phrase_translations]
  COVER --> MATCH
  LANG --> DEDUP[gold.dedup_targets]
  COVER --> DEDUP
  SLV --> ISSUES[gold.quality_issues]
  COVER --> ISSUES
  MATCH --> ISSUES
  ISSUES --> TESTS[dbt data tests]
  ISSUES --> FLAGS[gold.note_flags]
  ISSUES --> VALID[gold.validated_translations]
  MATCH --> VALID
  FLAGS --> WRITE[Anki issue tags and flagged export copies]
  DEDUP --> WRITE
```

Bronze retains raw fields, raw tag strings, and source provenance. Live notes are
read in batches; database inserts use bounded column arrays inside one transaction.
An insert failure rolls back the entire replacement, preserving the previous table.
JSON snapshots and issue CSVs are written incrementally through atomic file replacement.
Silver performs
normalization once in a dbt Python table, using standard-library Unicode/HTML
parsing. Other models are SQL views. Gold joins only on `hanzi_key` and never
silently collapses duplicates. File/line provenance points back to exported notes;
live provenance points to the Anki note. Rebuild silver after refreshing bronze.

## Matching rules

| Field | Normalization and check |
| --- | --- |
| Hanzi | Extract visible HTML when declared; Unicode NFKC; remove whitespace, punctuation, control/invisible characters, and variation selectors. Simplified/traditional remain distinct. |
| Existing tags | Compare unordered, deduplicated sets of **all** user tags, including emoji. Preserve emoji sequences, variation selectors, skin tones, and joiners. |
| Translation fields | Visible text, Unicode NFC, trim/collapse whitespace. English and Indonesian wording must agree across corresponding front/back fields. |
| Required fields | Note type, deck, front, back, hanzi; Mandarin additionally requires pinyin and English. |

For example, `你 好！`, `你好?`, and `<b>你好</b>` share a key. If two notes in
one language normalize to that key, both are flagged as duplicates. Hanzi
normalization is not applied to emoji tags or translation text.

`💎 🦈` and `🦈 💎` are the same tag set. `💎` and `💎 🦈` differ. Tags under
`anki_insights::quality::` are excluded so diagnostic flags do not cause new
mismatches. `token_duplicate` is also excluded from this equality check because
it is synchronized from Mandarin separately. Every other original tag, including
emoji, must still match and is never added, removed, or copied by the checker.
The separate `sync` command makes these tags match Mandarin before the audit.

`gold.dedup_targets` records the desired `token_duplicate` state of each
translation. A missing or duplicate Mandarin parent blocks dedup synchronization
for that hanzi until its cardinality issue is resolved. Existing duplicate
English/Indonesian notes all receive the unique Mandarin parent's state and remain
flagged as duplicates. `gold.validated_translations.token_duplicate` exposes the
Mandarin state so downstream views can include or filter these phrases explicitly.

Text consistency requires Mandarin English = English front = Indonesian back,
and Mandarin back = Indonesian front = English back. These checks flag paraphrases
as differences; they cannot prove semantic correctness.

## Issue tags

Every tag below starts with `anki_insights::quality::`.

| Suffix | Notes flagged |
| --- | --- |
| `missing_mandarin`, `missing_english`, `missing_indonesian` | Existing notes for a hanzi lacking that language |
| `duplicate_mandarin`, `duplicate_english`, `duplicate_indonesian` | Every duplicate in that language, including normalization collisions |
| `missing_hanzi` | The note whose hanzi is blank after normalization |
| `missing_front`, `missing_back`, `missing_pinyin`, `missing_english_field` | The note with that missing field |
| `missing_note_type`, `missing_deck_name`, `invalid_language` | The malformed note |
| `tag_mismatch` | All notes sharing a hanzi whose existing tag sets differ |
| `sequence_mismatch` | All notes in a complete group whose sequence values differ |
| `wrong_note_type` | Notes using a type other than 中文 for Mandarin or Lang for translations |
| `pinyin_error` | Mandarin notes whose pronunciation conversion fails during sync |
| `english_translation_mismatch` | Both notes in each pair with conflicting English text |
| `indonesian_translation_mismatch` | Both notes in each pair with conflicting Indonesian text |

The audit retains and reports an existing `pinyin_error`, even if Pinyin already
contains text. Only a subsequent sync that successfully regenerates pronunciation
clears this diagnostic; audit-only checks cannot validate pronunciation generation.

Missing notes cannot themselves be tagged, so surviving counterparts carry the
missing-language flag. If an entire deck is empty, the same flags apply to all
surviving phrase groups; `all_languages_present` also fails. If every deck is empty,
the tests fail but there are no notes available to tag.

To review in Anki's browser, search for a specific tag, for example:

```text
tag:anki_insights::quality::tag_mismatch
tag:anki_insights::quality::english_translation_mismatch
```

## Offline TXT workflow

The existing tag column is **required**. Export note type, deck name, fields, and
tags in this order. Optional sequence values are identified by a
`#sequence column:N` header; other identifier columns are unsupported. Keep the Anki
`#separator:tab`, `#html`, `#notetype column`, `#deck column`, and `#tags column`
headers. Quoted tabs, quotes, and multiline fields are supported.

| File | Note fields between deck name and tags |
| --- | --- |
| `data/bronze/anki/mandarin.txt` | front (hanzi), pinyin, back (Indonesian), English |
| `data/bronze/anki/english.txt` | front (English), back (Indonesian), hanzi |
| `data/bronze/anki/indonesian.txt` | front (Indonesian), back (English), hanzi |

```bash
anki-warehouse load --offline
anki-warehouse check --offline
```

The offline command audits the loaded snapshot and emits flagged export copies;
it never connects to Anki. Use the live command to apply verified flags to existing
cards. Export copies are review artifacts, not an automatic import/update mechanism.
Copies for decks that become empty are removed on the next check. Report paths
are checked before building so they cannot overwrite the database or source exports.
The loader accepts `--mandarin`, `--english`, `--indonesian`, and `--database` paths.
Offline deck defaults are `🇨🇳::🇨🇳`, `🇨🇳::🇦🇺`, and `🇨🇳::🇮🇩`; use the deck
override options when loading exports from the legacy layout or named decks.
Malformed or empty exports fail before replacing the prior bronze snapshot.

For direct dbt work, use the same absolute database path:

```bash
export ANKI_DUCKDB_PATH="$PWD/data/warehouse/anki.duckdb"
dbt run --project-dir warehouse/dbt --profiles-dir warehouse/dbt
dbt test --project-dir warehouse/dbt --profiles-dir warehouse/dbt
dbt docs generate --project-dir warehouse/dbt --profiles-dir warehouse/dbt
```

Plain `dbt test` returns and stores issue rows under `quality_tests`; the
`anki-warehouse check` command performs the Anki writeback. Run models before tests so
all gold reports exist even if data fails. `dbt build` also works but may skip
downstream models after a failed upstream test.

Build downstream models on `{{ ref('gld_validated_translations') }}`. In SQL:

```sql
select * from gold.phrase_coverage where not is_complete or not tags_match;
select * from gold.quality_issues;
select * from gold.note_flags;
select sequence, hanzi_key, pinyin, english_front, indonesian_front
from gold.validated_translations order by sequence_number;
```

References: [dbt DuckDB adapter](https://github.com/duckdb/dbt-duckdb),
[dbt Python models](https://docs.getdbt.com/docs/build/python-models), and
[dbt data tests](https://docs.getdbt.com/docs/build/data-tests).
