# Spanish comparison data

## Word list

The [checklist](frequent_words.txt) contains 3,000 headwords in approximate frequency order, with a preference for everyday Mexican Spanish. It retains 2,901 entries from the previous 5,244-word project list and adds 99. The original 5,000-word source predates that list. Its upstream source and license remain unidentified.

## Selection and order

The ranking gives 60% weight to Mexican film dialogue and 40% to broader Spanish usage. Both inputs were scaled to occurrences per million words before combining them.

- **Mexican speech** uses the Mexican column (`mx_orf`) in the [plain](https://github.com/francojc/activ-es/blob/activ-es-v.02/activ-es-v.02/wordlists/plain/aes1grams.csv) and [part-of-speech tagged](https://github.com/francojc/activ-es/blob/activ-es-v.02/activ-es-v.02/wordlists/tagged/aes1tagged.csv) unigram tables from [ACTIV-ES v0.2](https://doi.org/10.5281/zenodo.1492613), Francom, Hulden and Ussishkin ([2014](https://aclanthology.org/L14-1543/)). Film dialogue favours conversational vocabulary and can overrepresent particular settings and slang.
- **General Spanish** uses the Spanish frequency estimates in [wordfreq 3.1.1](https://github.com/rspeer/wordfreq). This adds evidence for words less common in film dialogue, including work, technology and public services.

The review grouped inflections under headwords using the project's verb lookup, [spaCy's Spanish lemma data](https://github.com/explosion/spacy-lookups-data/blob/master/spacy_lookups_data/data/es_lemma_lookup.json), and manual corrections. The tagged counts helped distinguish verbs from other uses. Ambiguous forms, accents in subtitles and inconsistent tagging can affect the order.

The selection excludes proper names, fragments, repetitive verb forms and predictable adverbs such as `rápidamente` alongside `rápido`. It keeps distinct meanings such as `ir` and `irse`, `comer` and `comida`, and accent contrasts such as `si` and `sí`. Mexican usage takes priority in choices such as `ustedes`, `platicar`, `computadora`, `celular` and `jitomate`. The list includes informal and potentially offensive language.

Manual selections preserve useful everyday topics such as directions, food, calendar words and numbers even when their frequency falls below the cutoff. The result is a learner priority list. Individual positions should not be read as national frequency ranks or CEFR levels. All 3,000 spellings occur as Spanish entries in the English Wiktionary extract described below.

Spelling references include the RAE and ASALE *Diccionario panhispánico de dudas* entries for [guion](https://www.rae.es/dpd/guion), [video](https://www.rae.es/dpd/video), [chofer](https://www.rae.es/dpd/chofer), [periodo](https://www.rae.es/dpd/per%C3%ADodo) and [fútbol](https://www.rae.es/dpd/f%C3%BAtbol). Comparisons also accept selected regional or older spellings.

## Credits and lookup

The [ACTIV-ES repository](https://github.com/francojc/activ-es/tree/activ-es-v.02) includes its [license](https://github.com/francojc/activ-es/blob/activ-es-v.02/LICENSE). Only the frequency estimates informed the ranking. The corpus and tables are not bundled.

wordfreq data © 2022 Robyn Speer, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The data incorporates OpenSubtitles, Google Books Ngram Viewer, and freely available SUBTLEX lists by Marc Brysbaert and colleagues among other sources. See the [wordfreq notices](https://github.com/rspeer/wordfreq/blob/master/NOTICE.md) for credits and terms.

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
