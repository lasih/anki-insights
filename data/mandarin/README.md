# Mandarin 🇨🇳 command guide

Run these commands from the project root (`anki-insights/`), in order.
This guide assumes your deck is named `🇨🇳`; replace it if your flag differs.
The deck commands include its subdecks and suspended cards.

## Before starting

Complete the [project installation](../../README.md#install), including NLP
dependencies, then activate your environment:

```bash
source .venv/bin/activate
```

Keep Anki open with AnkiConnect available at `http://localhost:8765` for every
`deck-vocabulary`, `frequency-dedup`, and `dedup` command.
Mandarin needs no separate model download.

Create the source folder:

```bash
mkdir -p data/mandarin/sources
```

Save your frequency list as `data/mandarin/sources/frequent_words.txt`:
UTF-8, one Chinese word or entry per line, most frequent first. This file is not
provided yet. For a list containing ranks, counts, or translations, see the
[column options](../../docs/usage.md#input-and-output).

These commands read the `Front` field. If your Chinese sentence is in another
field, append `--field "Sentence"` (using its actual name) to every
`deck-vocabulary`, `frequency-dedup`, and `dedup` command below.

## 1. Import your frequency list

```bash
anki-insights frequency-vocabulary data/mandarin/sources/frequent_words.txt --language zh --normalization lemma
```

## 2. Export vocabulary from your deck

```bash
anki-insights deck-vocabulary --deck "🇨🇳" --language zh --normalization lemma
```

## 3. Find missing words

```bash
anki-insights missing-words --language zh --normalization lemma
```

Open `data/mandarin/vocabulary/zh_missing_lemmas.txt` for missing targets and
`data/mandarin/vocabulary/zh_coverage.csv` for coverage details. This step compares
saved inventories and can run with Anki closed.

## 4. Preview frequency removal candidates

```bash
anki-insights frequency-dedup --deck "🇨🇳" --language zh --dry-run
```

Review `data/mandarin/reports/frequency_selection.csv`, including each sentence's
meaning and grammar. The preview writes a report without changing Anki tags.

## Apply tags after reviewing

```bash
anki-insights frequency-dedup --deck "🇨🇳" --language zh
```

This refreshes `frequency_duplicate` tags on candidate notes after verifying that
the selected notes preserve covered frequency entries. It does not delete notes.

## General word dedup: all vocabulary

This analyzes all vocabulary in your deck and needs no frequency list or saved
inventory. For Mandarin, lemma mode uses the same word segmentation and script
normalization described below.

Preview without changing tags:

```bash
anki-insights dedup --deck "🇨🇳" --language zh --normalization lemma --no-tag-duplicates
```

Open the CSV path printed as `report=` under `data/mandarin/reports/`.
After reviewing it, apply the tags:

```bash
anki-insights dedup --deck "🇨🇳" --language zh --normalization lemma
```

This refreshes `lemma_duplicate` for notes adding no new normalized vocabulary.
The command also refreshes `lemma_review`, but Mandarin analysis does not infer
grammar differences. Review sentence meaning yourself. No notes are deleted or
moved. After editing Anki, repeat this preview and tagging step to refresh these
classifications.

## Mandarin matching and refreshes

Mandarin `lemma` mode segments Chinese words and, when OpenCC is installed,
normalizes traditional characters to simplified. Review segmentation in the
coverage report; this mode does not infer inflected grammatical forms.

After editing or moving notes in Anki, rerun steps 2–4. After changing your
frequency list or upgrading a normalization profile, rerun all four steps so both
inventories use compatible evidence. Generated outputs are replaced on reruns.
