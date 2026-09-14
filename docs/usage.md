# Command and Python API reference

Deduplicate, invert, flag, and audit vocabulary in Anki notes from a Python API or CLI.
Live commands require Anki running with AnkiConnect (default: `http://localhost:8765`).

## Install

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

The base install supports whitespace word-count flags and inversion. For language-aware
word counts, deduplication, and vocabulary analysis:

```bash
python -m pip install -e '.[nlp]'
python -m spacy download en_core_web_sm
# Optional: fr_core_news_sm or es_core_news_sm
```

Supported languages: English (`en`), French (`fr`), Spanish (`es`), Indonesian (`id`),
Mandarin (`zh`), Japanese (`ja`), and Vietnamese (`vi`). English, French, and Spanish
use a blank spaCy tokenizer when their model is unavailable; install the model for
lemmatization. NLP libraries load only when their tokenizer is constructed.
Explicit `--normalization lemma` requires the English/French/Spanish model instead
of falling back silently. Indonesian uses spaCy tokenization and `spacy-lookups-data`,
included in the NLP extra, with conservative normalization rules.

## Flag phrases by length

```bash
anki-insights less-than-words 5 --deck "🇮🇩" --language id
anki-insights over-words 12 --deck "🇦🇺" --language en
```

These add `less_than_5_words` and `over_12_words` respectively. Only the `Front` field
is counted; use `--field "Expression"` if your front field has a different name.
Comparisons are strict: a three-word front is not flagged by `less-than-words 3`.
Thresholds must be non-negative integers.

Use `--language` to count words with the appropriate segmenter: Jieba for Mandarin,
Sudachi for Japanese, Underthesea for Vietnamese, and spaCy for English, French,
Spanish, and Indonesian. For example, `你好世界你好` counts as three words with
`--language zh`. Repetitions count individually; dedup's unique-token sets are
never used for word counts. A segmenter is loaded once per analysis. Word counts
use spaCy's built-in language rules and do not load a trained model.

Without `--language`, counting uses whitespace; unspaced text then counts as one
word. Word units must contain a letter or number. Language tokenizers determine
boundaries, including contractions and compounds; whitespace mode counts each
contraction or hyphenated word once. HTML formatting, scripts, styles, images,
sound markers, and standalone punctuation do not count. Line breaks and block
elements separate words. An empty or missing front counts as zero.

Length tags are additive. Rerunning is harmless, but
editing a front does not remove an earlier tag automatically. Use Anki's browser
query `tag:less_than_5_words` or `tag:over_12_words` to review and prune notes.
The commands tag notes; they do not delete them. `--dry-run` reports matches without
adding tags. All live commands accept `--anki-url`.

## Deduplicate

```bash
anki-insights dedup --deck "🇦🇺" --language en
anki-insights dedup --deck "🇮🇩" --language id --no-tag-duplicates
anki-insights dedup --language en  # Small offline demo
```

Dedup processes notes in the order returned by AnkiConnect. It keeps a note when
its normalized front contributes at least one unseen token. Notes adding no new
vocabulary, including empty fronts, receive `token_duplicate`. This is vocabulary
coverage: after keeping “apple” and “banana”, “apple banana” is a duplicate.
The back is ignored. CSV reports go to `data/<language>/reports/` (`--output-dir` to override).

`--cache-path tokens.json` retains seen vocabulary for incremental runs. Reusing a
cache against the same deck can mark previously kept notes as duplicates because
their vocabulary is already seen. Omit it for a fresh analysis.

### Compact decks with lemma and form review

Use the same explicit normalization strategy as the coverage workflow:

```bash
# Preview a report without changing Anki tags.
anki-insights dedup --deck "🇮🇩" --language id --normalization lemma --no-tag-duplicates

# Refresh the two review tags in Anki after generating the report.
anki-insights dedup --deck "🇮🇩" --language id --normalization lemma
```

Lemma dedup processes notes in AnkiConnect order and writes a separate CSV and
normalization profile under `data/<language>/reports/`. Each report shows the note ID, sentence,
original forms, form-to-lemma mappings, and new lemmas/forms/grammatical features.
It classifies notes as follows:

| Status | Meaning | Anki tag |
| --- | --- | --- |
| `KEEP` | Adds at least one new lemma | None |
| `REVIEW_FORM` | Lemmas already covered, but adds a form or grammatical feature | `lemma_review` |
| `DUPLICATE` / `EMPTY` | Adds no new lemma, form, or detected grammatical feature | `lemma_duplicate` |

Start compaction with `tag:lemma_duplicate`, then inspect `tag:lemma_review` to
decide which additional forms you need. For example, “I went home” is retained
for form review after “I go home”; the irregular form is not classified as
redundant. Indonesian `belajar` and `pelajaran` retain distinct lemmas despite
their related roots. Related roots never make a note redundant.

`KEEP` and `REVIEW_FORM` notes both contribute to subsequent coverage: review notes
are retained until you decide otherwise. The command does not delete notes.
Vocabulary-based candidates can still teach different meanings or word order;
this is not a semantic-equivalence test or a guaranteed minimum-size deck.
Each tagging run refreshes only `lemma_duplicate` and `lemma_review` on the analyzed
notes, so edited notes do not retain an outdated classification. If tagging fails,
the completed report remains available; rerun to refresh tags. The preview option
does not change either tag. Lemma mode requires `--deck` and does not accept token
caches, whose vocabulary-only state cannot preserve form/grammar evidence.

Without `--normalization`, dedup retains its original behavior for existing scripts.
`--normalization surface` uses the shared surface tokenizer. Report names distinguish
flag/emoji deck names to prevent reports for different decks overwriting one another.

## Find missing frequent words

Use a frequency list you choose to find vocabulary absent from your decks. The
three commands share UTF-8 text files with one distinct normalized word per line.
Only `deck-vocabulary` needs Anki running with AnkiConnect. These commands read
notes without adding tags or changing cards.

```bash
# 1. Read the Indonesian deck's target-language field (Front by default).
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma

# 2. Tokenize your downloaded frequency file (supply your own path).
anki-insights frequency-vocabulary /path/to/indonesian-frequency.txt --language id --normalization lemma

# 3. Compare the saved lists and write the review list.
anki-insights missing-words --language id --normalization lemma
```

The explicit lemma workflow is recommended for learning-oriented coverage. Keep
`--normalization lemma` on all three commands. Omitting it retains the original
surface-only workflow; `--normalization surface` also selects that behavior.

The commands write these files under `data/<language>/vocabulary/` (ignored by Git):

The language directory uses a readable name: `indonesian`, `english`, or `mandarin`,
for example. Aliases such as `id` and `indonesian` resolve to the same directory.

| File | Contents | Order |
| --- | --- | --- |
| `id_deck_words.txt` | All distinct tokens in the selected deck fields | Alphabetical |
| `id_frequent_words.txt` | Distinct tokens from your frequency file | First source line containing each token |
| `id_missing_words.txt` | Frequent forms without an exact or lemma match (includes related roots to review) | Same order as the frequent list |

Lemma mode also writes `id_coverage.csv`, `id_related_words.txt`,
`id_missing_lemmas.txt`, and an
`.analysis.json` file beside each deck/frequency word list. The text lists retain
normalized surface forms for inspection. The analysis files retain each form's
lemma, root, and grammatical features, including multiple analyses when a form
appears in different contexts. They record the normalization strategy, model/data
versions, and checksums. Comparison rejects missing/stale analyses, different
languages, or mismatched profiles; regenerate both inputs with matching settings.
Surface exports invalidate their previous lemma analyses.
Refreshing either inventory also removes its language's derived coverage and
missing-word reports. Rerun `missing-words` after each refresh. Switching to a
surface comparison removes the previous lemma reports, so they cannot be mistaken
for results of the new comparison. Failed parsing leaves previous outputs intact;
a write failure may leave reports absent or incomplete, in which case rerun.

The coverage CSV explains each frequency entry using four statuses:

| Status | Meaning | Counts as covered? |
| --- | --- | --- |
| `exact` | Same normalized form occurs in the deck | Yes |
| `lemma` | A deck form has the same lemma | Yes |
| `related` | Only a shared root was found | No; review the related forms |
| `missing` | No matching form, lemma, or root was found | No |

Each row includes the matching deck forms. The related list is a subset of the
missing list, not additional missing words. Coverage uses distinct frequency
**forms** as the denominator, so exact and lemma counts are directly comparable;
several frequency forms sharing a lemma can each be covered.

Use `id_missing_lemmas.txt` as the compact list for planning new sentences: each
uncovered lemma appears once, in order of its first missing frequency form.
The original missing forms and coverage CSV remain available for choosing useful
examples. Different derived lemmas remain separate even when their roots match.

`missing-words` prints deck/frequency vocabulary sizes, covered/missing counts,
and the percentage of distinct frequent tokens found in the deck. An empty
frequency list reports `coverage=n/a`. Review the missing words, write sentences
containing them, add those notes in Anki, then rerun steps 1 and 3. Rerun step 2
when you change your frequency source or its parsing options. Each command
replaces its own output after successful processing; inventories are snapshots,
so words removed from the deck disappear on the next export.

Use `--language en` for English and `--language zh` for Mandarin; their filenames
start with `en_` and `zh_`. All currently supported languages work, and aliases
such as `indonesian` and `mandarin` use the same canonical filenames. Use
`--output-dir PATH` on all three commands to keep another set of inventories.

The deck export includes every note returned by the deck search, including new,
suspended, and buried cards, and subdecks. It reads only `Front`; use
`--field Expression` or `--field Back` when that holds your target-language text.
Missing fields produce an error to prevent misleading coverage results; empty
fields count toward `empty` in the summary. Repeat `--deck` to combine multiple
decks in one language inventory (overlapping notes count once):

```bash
anki-insights deck-vocabulary --language en --normalization lemma --deck "English" --deck "English extra"
```

Include every desired deck on each export: separate exports for the same language
and output directory replace one another.

### Frequency file formats

By default the importer tokenizes each complete line, so use a file containing
only target-language words or text. Blank lines and lines beginning with `#` between
records are ignored, as is a UTF-8 BOM. Use `--word-column` to exclude translations, counts,
or other metadata; columns are **1-based** and split on whitespace by default.
There is no automatic language detection or dictionary-based spelling check.

```bash
# Lines such as: 1 saya 987654
anki-insights frequency-vocabulary frequency.txt --language id --normalization lemma --word-column 2

# Tab-separated rank, word, count, translation, with one header line
anki-insights frequency-vocabulary frequency.tsv --language id --normalization lemma \
  --word-column 2 --delimiter tab --skip-lines 1

# CSV word,count rows (quoted and multiline cells supported)
anki-insights frequency-vocabulary frequency.csv --language en --normalization lemma \
  --word-column 1 --delimiter comma

# Audit only the first 3,000 distinct tokens from the saved frequency list
anki-insights missing-words --language id --normalization lemma --limit 3000
```

The input must already be ordered from most to least frequent: counts are not
used to sort it. Tokens first encountered on the same line are sorted
alphabetically, so use one word entry per line to preserve precise priority.
`frequency-vocabulary --limit N` optionally limits the saved list itself.
Limits count distinct normalized tokens, which can differ from source entries
when one entry splits into several words. Use UTF-8 files; convert other encodings
before import. Malformed quoted rows and rows missing the selected column fail
with the starting line number and preserve the previous inventory. Limits stop
processing after the requested distinct words; remaining rows are not parsed.

### What counts as coverage

Both sources use the same cleanup, Unicode/case/apostrophe normalization, and
language tokenizer. HTML, script/style content, sound/image markers, cloze labels
and hints (including nested clozes), punctuation-only tokens, and digit-only numbers
are excluded. Media elements separate adjacent words. Common
function words and written number words such as `one`, `two`, `dua`, and `tiga`
are retained. Words are matched as whole tokens, so `art` is not covered by `cart`.

In **surface mode**, English, Indonesian, French, and Spanish use spaCy's blank
language rules, independent of installed trained models. `dog` and `dogs` remain
separate. In **lemma mode**, English/French/Spanish use their trained spaCy
lemmatizers on full sentences, preserving context until normalization. Both
dedup and coverage use the same `LexicalNormalizer`. No stopword or number-word
filter is applied. Dedup token caches must not be used as vocabulary inventories.
Unicode composition and apostrophe variants are normalized before the model sees
the text, so `don't` and `don’t` receive the same analysis. Ambiguous English
contractions `'d` and `'s` retain their contracted keys with `Ambiguous=Yes` in the
analysis: they do not establish coverage of `would`, `have`, or `be` by themselves.

Indonesian lemma mode normalizes lookup-supported active/passive forms and
dictionary-validated clitics: `menjual`/`dijual` → `jual`, and `sepatuku`/`sepatumu`
→ `sepatu`. It preserves derivational suffixes and forms such as `belajar`,
`pelajaran`, and `makanan` as distinct lemmas; the broad spaCy lookup supplies
their related roots for review. Selected lexicalized `-nya` forms are preserved.
Lexicalized or ambiguous forms such as `mengapa`, `menurut`, and `menarik` also
remain distinct; their roots are review hints. Question-particle stripping needs
whole-word lookup evidence, an explicit hyphen, or a recognized grammatical host,
so `Paskah` is not reduced to `pas`. Unknown or unrecognized forms remain unchanged.
Active/passive pairs retain derivational suffixes: `mencintai` and `dicintai`
share the key `cintai` and the review root `cinta`. Passive recognition requires a
dictionary-supported voice pair; a known remainder alone is insufficient.
These conservative rules are heuristics, not a complete morphological or meaning analysis. Inspect surprising
matches in the CSV; a shared root alone does not establish vocabulary coverage.

Mandarin uses Jieba and, when OpenCC is installed, converts traditional characters
to simplified characters before segmentation. Japanese retains the existing
Sudachi dictionary forms; Vietnamese retains Underthesea's compound tokens.
Regenerate both inventories after changing tokenizer libraries, dictionaries,
or OpenCC availability.
Each Mandarin tokenizer uses its own Jieba dictionary, so process-global custom
words in another script do not change the analysis. Written `〇` and extended Han
characters are retained alongside ordinary Chinese characters.

This measures presence in the selected text, not mastery, every meaning of a
word, or complete language coverage. Segmenters can split a standalone frequency
entry differently from the same characters in a sentence, especially in Mandarin.
Review unexpected gaps and choose a frequency source suited to your goals.
In particular, English homographs can receive the wrong lemma even in a sentence
(for example `axes` can refer to tools or coordinate axes), and Jieba can join
short words differently in different sentences. Lemma matches are automated
evidence, not a guarantee of matching meaning. The percentage weights each
distinct frequency entry equally; it is not the percentage of running speech you
understand. Use `--limit 100` or `--limit 500` to prioritize the highest-ranked gaps
in a separate `--output-dir` if you want to retain the full report too.

The same operations are available offline through the Python API:

```python
from anki_insights import (
    build_vocabulary_tokenizer,
    deck_vocabulary,
    frequency_vocabulary,
    find_missing_words,
    save_words,
)

tokenizer = build_vocabulary_tokenizer("id")
notes = [{"noteId": 1, "fields": {"Front": {"value": "Saya makan nasi."}}}]
deck = deck_vocabulary(notes, tokenizer)
frequent = frequency_vocabulary(["saya", "makan", "minum"], tokenizer)
result = find_missing_words(deck.words, frequent)
assert result.missing_words == ["minum"]
save_words(result.missing_words, "data/indonesian/vocabulary/id_missing_words.txt")
```

`export_deck_vocabulary(..., client=...)` runs the live export;
`import_frequency_vocabulary(...)` and `export_missing_words(...)` are the file
workflow adapters. Each accepts `output_dir=`. Deck note bodies and spaCy inputs
are processed in bounded batches; only the note IDs and distinct vocabulary grow
with collection size.

For the lemma workflow, pass `normalization="lemma"` to the deck/frequency
exporters, then call `export_lemma_coverage(...)`. This final comparison is offline
and does not load NLP libraries. The pure APIs `collect_inventory(...)`,
`compare_inventories(...)`, and `dedup_lemmas(...)` accept a shared
`LexicalNormalizer("id")` or another supported language.

## Invert

```bash
anki-insights invert --source-deck "🇮🇩" --target-deck "🇦🇺"
```

Invert excludes source notes tagged `copied_source`, skips blank fronts/backs,
and creates copies with the fields swapped, preserving HTML. It tags successfully
copied sources `copied_source` and their new notes `copied_inverted`; failed
creations leave their sources untagged. Originals are unchanged apart from tags.
A timestamped `data/shared/backups/` directory contains `snapshot.json`, `created.jsonl`, and
`run_summary.json`. Snapshots are saved before creating notes. Each completed
batch is tagged before the next batch is created. The journal records source and
target IDs before tagging, so completed copies remain identifiable if a later
request fails. A failed run may have completed earlier batches; the final summary
is written only after the run succeeds. Use `--front-field`, `--back-field`,
`--model-name`, `--source-tag`, `--target-tag`, or `--backup-root` as needed.

## Python API

```python
from anki_insights import less_than_words, over_words, run_word_flag

notes = [{"noteId": 1, "fields": {"Front": {"value": "Bonjour le monde"}}}]
assert less_than_words(notes, 4) == [1]
assert over_words(notes, 3) == []

mandarin = [{"noteId": 2, "fields": {"Front": {"value": "你好世界你好"}}}]
assert over_words(mandarin, 2, language="zh") == [2]

# Live tagging, or dry_run=True to preview:
result = run_word_flag("French", 12, "over", language="fr", dry_run=True)
print(result.tag, result.note_ids, result.total)
```

```python
from anki_insights import dedup_texts, SpacyTokenizer

result = dedup_texts(
    ["Bonjour le monde", "Bonjour monde"],
    tokenizer=SpacyTokenizer("fr_core_news_sm"),
)
print(result.keep_ids, result.duplicate_ids)  # One-based IDs for plain text
```

`Deduplicator.analyze`, `less_than_words`, and `over_words` accept note iterables
and run offline. `run_deduplication`, `Inverter`, and `run_word_flag` accept an
optional `client=` for testing or custom connections. `AnkiClient(batch_size=500)`
bounds note-fetch, creation, and tagging requests while preserving order.
`AnkiClient.iter_notes(ids)` fetches notes lazily. Dedup and word-count runners
consume this iterator, so fetched note bodies occupy at most one batch at a time.
Returned IDs and dedup report rows still grow with the collection. Inversion keeps
the source snapshot in memory, then builds and creates copies one batch at a time.

## Flag sentences without frequent vocabulary

```bash
anki-insights no-frequency-found --deck "🇮🇩" --language id --dry-run
anki-insights no-frequency-found --deck "🇮🇩" --language id
```

Reads `data/indonesian/vocabulary/id_frequent_words.txt` (or the respective
language's inventory). Use `--output-dir` for another inventory folder and
`--field` for the sentence field. Each sentence is checked independently against
all frequency entries: zero eligible token matches adds `no_frequency_found`.
One matching word is sufficient to retain a sentence, even if another sentence
already contains that word. Tokenization and HTML cleanup match default `dedup`,
including its language-specific segmentation and normalization; frequency entries
are processed with the same tokenizer. This is the default dedup behavior, not
its optional `--normalization surface` or `lemma` modes.

For Indonesian, the default ignored words are:
`ke ya ini itu yang dan di untuk dari dengan pada dalam oleh atau serta tetapi
tapi karena sebagai bahwa pun lah kah dong sih deh kok nih tuh`.
This small list excludes connectors and particles while retaining pronouns,
negation, auxiliaries and content words as learning targets. Extend it with
repeated `--ignore-word WORD` options, or disable it with `--no-default-ignores`.
Other languages have no default ignores. Ignored words cannot count as matches;
if every frequency entry is ignored, every sentence is selected.

Empty sentences are selected. Missing sentence fields and empty/unusable frequency
files raise errors before any tags are added. Tags are additive, like the word
count filters: reruns do not remove earlier tags. `--dry-run` reports the match
count without tagging. Neither mode deletes or suspends notes.

```python
from anki_insights import build_tokenizer, no_frequency_found, run_frequency_flag

ids = no_frequency_found(notes, ["di", "makan"], build_tokenizer("id"), language="id")
result = run_frequency_flag("🇮🇩", "id", dry_run=True)
print(result.note_ids, result.total)
```

## Keep a subset preserving frequent-word coverage

`no-frequency-found` only detects sentences with zero matches. To also flag
sentences whose frequent vocabulary is already represented by retained sentences:

```bash
anki-insights frequency-dedup --deck "🇮🇩" --language id --dry-run
anki-insights frequency-dedup --deck "🇮🇩" --language id
```

This uses the same exact/lemma matching as `missing-words --normalization lemma`,
including the saved frequency inventory's normalization evidence. A missing or
incompatible `.analysis.json` requires regenerating the frequency inventory with
`frequency-vocabulary ... --normalization lemma`.

In note order, first select sentences introducing at least one uncovered
non-ignored frequency entry. Restore representatives for any remaining covered
entries, including ignored particles. Then remove selected sentences whose
entries are all covered by other keepers. Every final keeper is necessary:
removing it would lose at least one covered frequency entry. Flag the rest as
`frequency_duplicate`, including sentences with zero matches. Words outside the
frequency list do not justify keeping a sentence. This is not a globally minimum
sentence set. Related roots alone never count as matches.

Indonesian ignores control initial selection priority, not the regression check.
An ignored word's only example is retained when required to preserve full-file
coverage. Use `--no-default-ignores` to give all entries equal initial priority,
or repeat `--ignore-word WORD` to deprioritize additional entries. Coverage is
measured over the selected deck and field; it may differ from inventories exported
from multiple decks or older snapshots.

Both runs write `data/<language>/reports/frequency_selection.csv`, showing each
sentence's status, matching entries, newly covered entries, and essential entries
that no other retained sentence covers. Override it with
`--report-path`. `--output-dir` selects the frequency inventory folder. The CLI
prints full-file covered entry counts before and after selection, and
`coverage_verified=true` on success. Before any report or tag changes, the
operation rebuilds inventories from the original and retained sentence evidence
and checks them using the same `compare_inventories` operation as the vocabulary
workflow. The sets of covered entries must be identical, not merely their counts.
Any lost entry (including ignored words) aborts the operation and is named in the
error. Both comparisons use the same frequency inventory and normalization profile.
Dry runs do not change Anki. Live runs refresh `frequency_duplicate` on the selected
deck's notes so retained notes lose stale selection tags. Other tags, including
`no_frequency_found`, are untouched. No notes are deleted or suspended.

Python APIs: `select_frequency_sentences(notes, frequent_inventory, normalizer)`
for offline analysis and `run_frequency_selection(deck, language, dry_run=True)`
for the report and Anki adapter. Both return kept/redundant IDs, covered entries
and per-note decisions.
