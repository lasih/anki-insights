# Spanish comparison data

## Word list

The supplied project list contained 5,000 distinct spellings. Its upstream source and license were not identified. The edited list keeps 4,830 of those spellings in their original relative order and adds 414, including corrections and replacements. Its 5,244 entries form a learner checklist. Position is an approximate priority, not a measured frequency rank or a CEFR level.

The review checked each retained or added spelling against Spanish entries from English and Spanish Wiktionary. All occur in at least one extract. Dictionary presence alone cannot establish meaning, frequency or usefulness. The review removed names such as `Catherine`, corrected spelling errors such as `escalofío` → `escalofrío`, and consolidated verb forms such as `tenía` and `tuviera` under `tener`. It keeps common nouns, lexicalized plurals, useful adjectives and pronominal verbs that can carry distinct meanings, including `gafas`, `gracias`, `dormido`, `ir` and `irse`.

Additional candidates came from the top 5,000 Spanish forms in [wordfreq 3.1.1](https://github.com/rspeer/wordfreq) and manual review of everyday vocabulary, including pronouns, greetings, numbers, weekdays and months. New words with a rank in that sample were interleaved at the corresponding positions in the edited sequence. Other additions follow the original entries.

Spelling references include the RAE and ASALE *Diccionario panhispánico de dudas* entries for [guion](https://www.rae.es/dpd/guion), [pícnic](https://www.rae.es/dpd/p%C3%ADcnic), [sexi](https://www.rae.es/dpd/sexi), [video](https://www.rae.es/dpd/video), [chofer](https://www.rae.es/dpd/chofer), [período](https://www.rae.es/dpd/per%C3%ADodo) and [fútbol](https://www.rae.es/dpd/f%C3%BAtbol). Each of these has a single target spelling in the list. Comparisons also accept selected regional or older spellings.

## Credits and lookup

Frequency data © 2022 Robyn Speer, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The data incorporates OpenSubtitles, Google Books Ngram Viewer, and freely available SUBTLEX lists by Marc Brysbaert and colleagues among other sources. See the [wordfreq notices](https://github.com/rspeer/wordfreq/blob/master/NOTICE.md) for credits and terms.

The dictionary checks and verb lookup use [English Wiktionary](https://en.wiktionary.org/) and [Spanish Wiktionary](https://es.wiktionary.org/) contributors' data, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), extracted by [Wiktextract](https://github.com/tatuylonen/wiktextract) via [Kaikki](https://kaikki.org/dictionary/Spanish/index.html). The frequency and dictionary adaptations are shared under that license.

The comparison lookup selects conjugated forms that both extracts link to one listed infinitive. It excludes competing readings and list entries. It also accepts English Wiktionary analyses of an infinitive followed by a single pronoun, such as `irnos`, where the Spanish extract has no corresponding entry. Ambiguous forms such as `fui` are left to spaCy. Dictionary errors, ambiguous readings and missed pronominal verbs remain possible.

## Rebuilding the verb lookup

Download the [English Wiktionary Spanish extract](https://kaikki.org/dictionary/Spanish/kaikki.org-dictionary-Spanish.jsonl) and the [Spanish Wiktionary extract](https://kaikki.org/dictionary/downloads/es/es-extract.jsonl.gz). The builder expects gzip-compressed JSONL. The first server can return gzip via HTTP content encoding. The following commands preserve that compression.

```bash
curl -fL -H 'Accept-Encoding: gzip' https://kaikki.org/dictionary/Spanish/kaikki.org-dictionary-Spanish.jsonl -o en-es.gz
curl -fL https://kaikki.org/dictionary/downloads/es/es-extract.jsonl.gz -o es-extract.jsonl.gz
python scripts/build_spanish_verbs.py en-es.gz es-extract.jsonl.gz data/spanish/sources/frequent_words.txt src/anki_insights/data/spanish_verbs.tsv.gz
```

The October 2026 files used here have the following SHA-256 values. Later downloads can change.

| File | SHA-256 |
| --- | --- |
| en-es.gz | `b25cd18584e510c516e4c9afac42a87e5acfd6bc1a13ea96a94057899521a427` |
| es-extract.jsonl.gz | `0a7a02456ecf34dd3419e0d5adf4f18da5531487dde31829d126afe86eade861` |
