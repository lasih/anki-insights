# Anki Insights

Maintain three independent Anki vocabulary decks from a small terminal interface.

## Setup

Install Python 3.10 or later, open Anki with AnkiConnect, then run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
anki-insights
```

For later runs, activate the environment again or run `.venv/bin/anki-insights` from the project directory.

Choose **Run all decks** to update duplicate tags, regenerate Mandarin pinyin fields, and export each deck's vocabulary. Choose **Preview** to see counts without changing Anki or writing files. Choose **Compare** to run all decks and compare them with the lists in `word-lists.json`. Edit that file to change a path; relative paths start from the file's directory. Each list may contain one word per line or ordinary text; it is tokenized with the same rules as the deck.

By default, the decks are 🇦🇺 (English), 🇮🇩 (Indonesian), and 🇨🇳 (Mandarin). Notes need `Front` and `Back`; Mandarin also needs `Pinyin`. Only cards in the exact deck are processed. Notes with cards in other decks must be moved into a single deck first, because Anki shares fields and tags across a note's cards.

The `vocabulary/` directory receives `en_words.txt`, `id_words.txt`, and `zh_words.txt`, with one unique word per line. A comparison also writes the corresponding `*_missing.txt`. These paths are relative to the directory where you run the command. Source lists already in `data/` are available for comparison.

## How it works

Each deck is analyzed separately, oldest note first. A note is tagged `!DUPLICATED` when all its front words already appeared in earlier notes; the tag is removed if that is no longer true. Empty fronts are reported and their tags left unchanged. Notes are never deleted. This identifies vocabulary coverage, not whether two sentences have the same meaning. The choice of order affects which notes get tagged.

Word matching ignores case and normalizes Unicode. English and Indonesian use written words (including internal apostrophes and hyphens); Mandarin uses Jieba word segmentation. English phrases are split into individual words: `get out` contributes `get` and `out`. Inflected forms such as `come` and `came`, spelling variants, and simplified/traditional forms remain distinct. HTML and Anki sound markers are ignored. Different meanings and expressions using familiar words are not distinguished. Chinese segmentation can miss context or split an unfamiliar word differently, so review the results.

Mandarin pinyin is generated using phrase readings and common spoken tone changes, including third-tone, 一 and 不 sandhi. Neutral tones use `5`; `v` represents `ü`. Pinyin is regenerated on every run. If it cannot be generated, the old pinyin is cleared and the note is reported. Automatic readings and tone changes can be wrong, especially for names, ambiguous characters, and long phrases: review them against a reliable pronunciation source before learning them. The program cannot guarantee pronunciation correctness.

## Command line

```bash
anki-insights --dry-run
anki-insights --deck zh
anki-insights --compare
anki-insights --compare-en data/english/sources/frequent_words.txt --compare-zh data/mandarin/sources/hsk_6.txt
anki-insights --output /path/to/words
```

Run `anki-insights --help` for all options. To change deck names, pass `--config decks.json`, where the file is a JSON object such as `{"en": "English", "id": "Indonesian", "zh": "Mandarin"}`. Omitted entries keep their defaults.

Processing is independent per deck. A failed deck is reported and the others continue. Anki changes happen as they are sent; if an error interrupts a run, fix it and rerun. No automatic backup or card deletion is performed.
