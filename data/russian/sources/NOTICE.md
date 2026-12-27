# Russian comparison data

The supplied Anki text export contains 3,000 ranked rows. Only the Russian word in the second tab-separated column contributes vocabulary. Translations, examples and definitions stay out of the learner list. The original source and its redistribution terms are unknown. The local backup `original_anki.tsv` is excluded from Git.

## Selection

The 3,800 entries in `frequent_words.txt` combine three groups.

- **2,712 entries from the export** remain after normalizing case and Unicode, restoring dictionary spellings such as `актёр`, choosing base forms, excluding names and fragments, and merging repetitions at their first rank. Review of the glosses and examples preserved entries such as `вина` (guilt) and `белка` (squirrel). Common expressions and useful forms such as `извините`, `дома` and `деньги` also remain.
- **1,000 additional frequency candidates** come from [wordfreq 3.1.1](https://github.com/rspeer/wordfreq). The builder considers the first 60,000 Russian entries, selects dictionary analyses and sums frequencies by lemma. It reviews the top 2,500 resulting lemmas against the original selection and an exclusion list. New candidates are interleaved by rank, preserving the original entries' relative order.
- **88 reviewed additions** cover remaining gaps in greetings, basic numbers, family, food, everyday objects and hyphenated words such as `кто-нибудь` and `по-русски`.

All entries passed a strict spelling check against the Russian dictionary shipped with [pymorphy3-dicts-ru](https://pypi.org/project/pymorphy3-dicts-ru/). The list is an approximate learning order. Dictionary presence does not establish a word's meaning in context, and combining frequency sources does not produce an exact ranking.

## Sources and terms

Frequency data © 2022 Robyn Speer, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The data incorporates OpenSubtitles, Google Books Ngram Viewer, and freely available SUBTLEX lists by Marc Brysbaert and colleagues, among other sources. See the [wordfreq notices](https://github.com/rspeer/wordfreq/blob/master/NOTICE.md) for all credits and terms.

Russian morphological data comes from [OpenCorpora](https://opencorpora.org/dict.php) contributors via [pymorphy3](https://pypi.org/project/pymorphy3/) and pymorphy3-dicts-ru 2.4.417150.4580142, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). The frequency and dictionary adaptations are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The runtime also uses [spaCy's Russian model](https://spacy.io/models/ru#ru_core_news_sm) for contextual lemmatization.

## Rebuilding the list

The checked-in list is ready to use. To rebuild with the original export, install the project dependencies and the additional build dependency below. The build used pymorphy3 2.0.6. A different dictionary, frequency library or input can change the result. Review the script's word choices before applying them to a different export.

```bash
python -m pip install wordfreq==3.1.1 pymorphy3==2.0.6
python scripts/build_russian_words.py data/russian/sources/original_anki.tsv data/russian/sources/frequent_words.txt
```

The original export's SHA-256 is `7771c9e8ba3af745bbcc3c45fbd8cb5d137d72573abc63ce2f6d5e2396d26e18`.
