# English word list sources

The [Australian English 10,000](australian_10000.txt) is the final vocabulary list for version 1 of the 🇦🇺 deck. It is the alphabetical union of the [foundation](frequent_words.txt) and [advanced](advanced_words.txt) checklists, with 3,065 and 6,935 distinct headwords respectively. The two levels share no headwords. The list stays fixed as new phrases cover the remaining targets.

The SHA-256 digest of the version 1 file in UTF-8 with LF line endings is `6b97c553ad85dbf5c27804b281022b4f808675c974722aaa3f91a51a59f56ca5`.

The checklist uses Australian spelling and vocabulary, including `honour`, `organise` and `petrol`. It keeps distinct Australian uses such as `licence` (noun) and `license` (verb), or `metre` (length) and `meter` (measuring device).

The checklist favours one entry per verb, including irregular forms. It keeps `frighten`, `think` and `see` and omits `frightening`, `thought` and `saw`, even when the latter can also be nouns. It also keeps the adjective in pairs such as `dishonest` and `dishonestly`. Unrelated matches such as `even` and `evening` stay separate. These choices affect the checklist only. The comparison tool still interprets note text in context.

## Foundation

The original project list was compared with a [similar learner word list](https://github.com/gokhanyavas/Oxford-3000-Word-List/blob/master/Oxford%203000%20Word%20List.txt) to repair joined phrases and restore omitted single words. The project list also contains other words, so it is not an exact reproduction of that list or a verified official Oxford list.

Common written forms were selected from the 2,000 most frequent English entries in [wordfreq](https://github.com/rspeer/wordfreq), version 3.1.1, and filtered using the Debian `wamerican` word list and a review of names and fragments. The resulting list was reduced to base forms. It is a modified selection, not a frequency ranking. The frequency data reflects several text sources through approximately 2021, not Australian English specifically.

## Advanced

The [builder](../../../scripts/build_english_words.py) starts with the first 60,000 English entries in wordfreq 3.1.1. It filters candidates with the same dictionary and reviewed additions, groups inflections and common adverbs under their headwords, converts spelling variants and sums the frequencies of the grouped forms. Reviewed exclusions remove names, fragments, redundant forms and some terms specific to the US.

The selection reserves 193 places for everyday and Australian vocabulary such as `footpath`, `bushfire` and `superannuation`. It fills the remaining places in descending frequency order, breaking ties alphabetically and skipping entries that the English source reader splits or changes. The 10,000 words form a learner selection based on general English frequency and editorial judgement. Their order does not indicate difficulty.

The review keeps plural nouns such as `goggles`, `tongs` and `sunglasses` in the forms learners use. It also keeps compounds such as `part-time` and `self-esteem`. The latter already credits `esteem` in sentence matching, so the advanced list counts the compound alone.

To reproduce the advanced and combined files, use Debian `wamerican` 2020.12.07-2 at `/usr/share/dict/american-english`. Run these commands from the project root in a virtual environment. Only the rebuild needs wordfreq and the Debian dictionary.

```bash
python -m pip install -e '.[en]' wordfreq==3.1.1 lemminflect==0.2.4 spacy==3.8.21
python scripts/build_english_words.py
```

## Data notices

Word frequency data: Copyright 2022 Robyn Speer; [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It includes data from OpenSubtitles, Google Books Ngram Viewer, and the freely available SUBTLEX lists by Marc Brysbaert and colleagues. See the [wordfreq notices](https://github.com/rspeer/wordfreq/blob/master/NOTICE.md) for all sources and terms.

The `wamerican` word list is derived from SCOWL, Copyright 2000-2011 Kevin Atkinson. Its permission notice states:

> Permission to use, copy, modify, distribute and sell these word lists, the associated scripts, the output created from the scripts, and its documentation for any purpose is hereby granted without fee, provided that the above copyright notice appears in all copies and that both that copyright notice and this permission notice appear in supporting documentation. Kevin Atkinson makes no representations about the suitability of this array for any purpose. It is provided "as is" without express or implied warranty.

See the [Debian SCOWL copyright file](https://sources.debian.org/src/scowl/2020.12.07-2/debian/copyright/) for the full notices.
