# English 🇦🇺 command guide

Deck: `🇦🇺` · Language: `en`

The deck flag matches your saved English export. If your Anki deck has another
name, replace `🇦🇺` in the commands.

Run these commands from the **project root** (the folder containing
`pyproject.toml`), not from this language folder. Open Anki with AnkiConnect
running at `http://localhost:8765`.

## 1. Prepare

Activate your existing environment:

```bash
source .venv/bin/activate
```

If NLP dependencies are not installed, run `pip install -e '.[nlp]'` once.
English lemma analysis also needs this model; install it once if missing:

```bash
python -m spacy download en_core_web_sm
```

Use `data/english/sources/frequent_words.txt` as your frequency source:
UTF-8, one word per line, most frequent first. Keep it separate from the
generated files in `vocabulary/`.

## 2. Rebuild inventories and preview selection

Run these commands in order. They generate files without changing Anki notes.

```bash
anki-insights frequency-vocabulary data/english/sources/frequent_words.txt --language en --normalization lemma

anki-insights deck-vocabulary --deck "🇦🇺" --language en --normalization lemma

anki-insights missing-words --language en --normalization lemma

anki-insights frequency-dedup --deck "🇦🇺" --language en --dry-run
```

Review these files, with paths relative to the project root:

- Missing learning targets: `data/english/vocabulary/en_missing_lemmas.txt`
- Missing source words: `data/english/vocabulary/en_missing_words.txt`
- Coverage evidence: `data/english/vocabulary/en_coverage.csv`
- Selection report: `data/english/reports/frequency_selection.csv`

Lemma coverage can match grammatical forms such as `dogs` and `dog`.
Review the evidence for ambiguous words; model predictions are not perfect.

## 3. Apply tags after reviewing the report

```bash
anki-insights frequency-dedup --deck "🇦🇺" --language en
```

This refreshes `frequency_duplicate` on candidates in the deck and its subdecks.
It does not delete or move notes. Review sentence meaning and grammar before
archiving candidates; coverage measures represented vocabulary, not mastery.

## General word dedup: all vocabulary

This analyzes all vocabulary in your deck and needs no frequency list or saved
inventory. Lemma mode keeps new lemmas and separates new word forms or grammar
for review, such as a newly encountered past-tense form.

Preview without changing tags:

```bash
anki-insights dedup --deck "🇦🇺" --language en --normalization lemma --no-tag-duplicates
```

Open the CSV path printed as `report=` under `data/english/reports/`.
After reviewing it, apply the tags:

```bash
anki-insights dedup --deck "🇦🇺" --language en --normalization lemma
```

This refreshes `lemma_duplicate` for notes adding no new vocabulary, forms, or
grammar, and `lemma_review` for new forms or grammar. Keep the review notes
pending your assessment. No notes are deleted or moved. After editing Anki,
repeat this preview and tagging step to refresh these classifications.

## 4. Refresh after editing Anki

```bash
anki-insights deck-vocabulary --deck "🇦🇺" --language en --normalization lemma

anki-insights missing-words --language en --normalization lemma

anki-insights frequency-dedup --deck "🇦🇺" --language en --dry-run
```

Repeat step 3 to refresh tags after reviewing the new report. If you change the
frequency source or update the NLP model or normalization profile, repeat
**step 2 in full**. Old built-in lemma profiles must be regenerated.

These commands read the `Front` field. If your sentences use another field, add
`--field "YourField"` to `deck-vocabulary`, `frequency-dedup`, and `dedup`.

[All commands and options](../../docs/usage.md)
