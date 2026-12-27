# Indonesian comparison data

The word list is adapted from MsFixer's [Pulau Bahasa Word Lists, Lemma v1.0b](https://pulaubahasa.wordpress.com/vocab-builders/pbwl/) (May 2025), licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The source is for noncommercial use. The original author asks readers to obtain the original files from the website rather than sharing them directly.

The list selects single-token lemmas from approximately the first 10,000 frequency-ranked entries, adds the most prominent lemmas of beginner word families, excludes acronyms and items without corroboration in the references below, and retains corroborated words from the project's original list. Forms are lowercased, normalized for comparison and deduplicated. It is an edited selection, not the original list or a verified frequency ranking. The CEFR family labels are estimates, and the selection is not exhaustive.

The Indonesian lookup is adapted from [MALINDO Morph](https://github.com/matbahasa/MALINDO_Morph), 2024 version, revision `e3ab07c435343d39d6ab3cb87cd9ba57c27f49d3`, by Hiroki Nomoto, Hannah Choi, David Moeljadi and Francis Bond, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It also uses Indonesian alternative spellings extracted by [Wiktextract](https://kaikki.org/dictionary/Indonesian/index.html) from English Wiktionary, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The extract used was based on the 2026-10-01 dump.

The lookup combines dictionary records, prefers checked entries, preserves some ambiguous forms, and converts forms with a documented common base to that base. It includes a small number of corrections for dictionary errors, distinct meanings and standard Indonesian spelling. Unknown words remain unchanged. The word selection was cross-checked against the dictionaries and an [unofficial KBBI word-list extraction](https://github.com/aryakdaniswara/kbbi-v6-wordlist) at revision `2f71c68296f07b89ad18376fed34355810c3c64b`; dictionary presence alone does not establish frequency or learner relevance.

The Wiktextract JSONL used to build the included lookup has SHA-256 `3ebda79fc5ed7abd1995e2a46294362f3f9282bcf74b892b4d9588d76bdc97f5`. The download below may provide a newer version.

To rebuild the lookup, download the MALINDO 2024 TSV and the [Indonesian Wiktextract JSONL](https://kaikki.org/dictionary/Indonesian/kaikki.org-dictionary-Indonesian.jsonl), then run:

```bash
python scripts/build_indonesian_lemmas.py malindo_dic_2024.tsv kaikki.org-dictionary-Indonesian.jsonl src/anki_insights/data/indonesian_lemmas.tsv.gz
```
