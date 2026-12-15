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

Choose **Run all decks** to update duplicate tags, regenerate Mandarin pinyin fields, and export each deck's vocabulary. Choose **Preview** to see counts without changing Anki or writing files. Choose **Compare** to run all decks and compare them with the lists in `word-lists.json`. Edit that file to change a path; relative paths start from the file's directory. English and Indonesian lists may contain one word per line or ordinary text. Mandarin lists must contain one complete word per line; trailing numbers such as the sense numbers in the included HSK list are ignored.

By default, the decks are 🇦🇺 (English), 🇮🇩 (Indonesian), and 🇨🇳 (Mandarin). Notes need `Front` and `Back`; Mandarin also needs `Pinyin`. Only cards in the exact deck are processed. Notes with cards in other decks must be moved into a single deck first, because Anki shares fields and tags across a note's cards.

The `vocabulary/` directory receives `en_words.txt`, `id_words.txt`, and `zh_words.txt`, with one unique word per line. A comparison also writes the corresponding `*_missing.txt`. These paths are relative to the directory where you run the command. Source lists already in `data/` are available for comparison.

## How it works

Each deck is analyzed separately, oldest note first. A note is tagged `!DUPLICATED` when all its front words already appeared in earlier notes; the tag is removed if that is no longer true. Empty fronts are reported and their tags left unchanged. Notes are never deleted. This identifies vocabulary coverage, not whether two sentences have the same meaning. The choice of order affects which notes get tagged.

Word matching ignores case and normalizes Unicode. For duplicate tags and vocabulary exports, English and Indonesian use written words (including internal apostrophes and hyphens); Mandarin uses Jieba word segmentation. English phrases are split into individual words: `get out` contributes `get` and `out`. Written forms such as `come` and `came` remain distinct for duplicate tags. HTML and Anki sound markers are ignored. Different meanings and expressions using familiar words are not distinguished.

English comparisons use base forms on both sides: `allowed` matches `allow`, and `actions` matches `action`. The source file contains one base form per line. The lemmatizer uses sentence context where available, but can misread ambiguous words. This does not change duplicate tags or the written-word export.

Indonesian comparisons also use base forms on both sides: `membaca` matches `baca`, and `anak-anak` matches `anak`. Related words with different meanings, such as `makan` and `makanan`, remain separate. The lookup uses MALINDO Morph and documented spelling variants: `nggak` matches `enggak`. Unknown and ambiguous forms can be missed, and dictionary errors or words with multiple meanings can still produce incorrect matches. For example, `sampingnya` does not currently match `samping`. Duplicate tags and the written-word export continue to use the written forms.

For Mandarin comparisons, the source words also help Jieba segment the card fronts. This affects the missing-word report only; duplicate tags and the exported deck words use the standard segmentation. Segmentation remains context-dependent and can still be wrong: for example, Jieba may treat `不是` as one word and overlook `不` and `是` in that card.

The included Mandarin source contains the distinct written forms from levels 1–6 of the [2025 HSK syllabus](https://hsk.cn-bj.ufileos.com/3.0/%E6%96%B0%E7%89%88HSK%E8%80%83%E8%AF%95%E5%A4%A7%E7%BA%B21219.pdf), in syllabus order. Entries with the same spelling but different senses are combined. The Mandarin missing-word report follows the source order; it cannot tell which meanings you know. HSK levels 7–9 and vocabulary outside the syllabus are not included.

The English source is a cleaned learner word list reduced to base forms. It is alphabetic, not frequency-ranked, and is not an exhaustive or specifically Australian vocabulary. Sources and data credits are in [data/english/sources/NOTICE.md](data/english/sources/NOTICE.md).

The Indonesian source combines a reviewed learner list with verified entries from the original project list. Its order approximately follows the learner list's frequency ranking, with less frequent beginner words and older entries added after the most common words. The Indonesian missing-word report follows that order. The list is not exhaustive; source credits, license terms and lookup build instructions are in [data/indonesian/sources/NOTICE.md](data/indonesian/sources/NOTICE.md).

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
