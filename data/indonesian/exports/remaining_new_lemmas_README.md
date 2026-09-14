# Finish the remaining Indonesian vocabulary

Import **[remaining_new_lemmas.txt](remaining_new_lemmas.txt)** into Anki.

1. Choose **File → Import** and select that file.
2. Select your **🇮🇩** deck and the **Basic** note type.
3. Check that **Front = Indonesian** and **Back = English**, then import.

The file contains **603 notes**, with tab-separated fields and the tag
`new_lemmas_remaining`. Its five metadata lines are not notes. The two earlier
500-note files are preserved; you do not need to import them again.

## What this adds

| Check | Result |
| --- | ---: |
| Missing entries reviewed | 680 |
| New notes to import | 603 |
| Missing frequency entries covered by these notes | 627 |
| Coverage before import | 2,301 / 2,981 — 77.19% |
| Expected coverage after import | 2,928 / 2,981 — 98.22% |
| Entries excluded | 53 |
| Previously covered entries lost | 0 |

The baseline was read from your live deck of **1,388 notes**. Every imported
sentence matches its assigned missing lemma under the project's current rules,
adds frequency coverage beyond the preceding rows, and contributes at least one
new frequency entry that no other sentence in this batch covers. No Indonesian
front duplicates a sentence in that live deck or either earlier import file.

Some sentences naturally cover more than one target. For example, a sentence
about a cooking ingredient may also cover a cooking verb. We omitted 24 redundant
draft sentences while preserving all 627 covered targets.

The 53 exclusions follow your instruction to include only targets that can be
matched in natural sentences. They include roots whose ordinary forms do not
match, questionable spelling variants, and uses that were not approved during
language review. This is **not a claim that every excluded entry is an invalid
word or can never occur naturally**. The frequency source and normalizer were
not changed to make the percentage higher.

See [the exclusions](remaining_lemmas_excluded.tsv) for each reason and the
normalizer's result for a more usual form. For example, `melayani` matches
`layani`, while the source asks for `layan`; `berbaring` remains `berbaring`.

## Check the result after importing

Run these from the project folder with your virtual environment active:

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

If the deck and frequency list otherwise stayed the same, expect **2,928 covered
entries** and **53 missing lemmas**. The current missing-word files still describe
your deck before this import; these commands refresh them afterward.

You can then preview any new redundancy with:

```bash
anki-insights frequency-dedup --deck "🇮🇩" --language id --dry-run
```

## Language and register

The examples mix ordinary conversation with the formal, literary, and specialist
vocabulary requested by the source list. An expression can be natural in its
setting without being suitable for every conversation.

- `cape`, `tau`, `bis`, `cuman`, and `ama` are informal spellings or forms. Neutral
  alternatives include `lelah`, `tahu`, `bus`, `hanya`, and `bersama`.
- `pol` is a regional intensifier; `oto` is a regional/older word for a car.
- `hamba` is courtly or literary first-person speech. Use `saya` or `aku` in
  ordinary conversation. `nasion`, `bayang`, and `mega` also need their supplied
  academic or literary context.
- `rank` and `hero` are gaming vocabulary. `estate` occurs in the borrowed phrase
  `real estate`. These do not represent every meaning of the English words.
- `Gus` is a culturally specific honorific. `Ibnu` occurs in the historical name
  `Ibnu Sina`; this is name coverage, not an everyday standalone Indonesian noun.
- `doktorandus` is an older university title, not a PhD. Its English translation
  retains the title. The animal name `banteng` is also retained in English.

Read the `register_note` column in the
[sentence audit](remaining_new_lemmas_audit.tsv) for the relevant examples.
Translations preserve the sentence's meaning rather than copying Indonesian
word order.

Every pair was drafted and reviewed by the assistant for grammar, natural usage,
and translation alignment. Automated checks verify matching, coverage, duplicate
fronts, and import structure. They cannot certify native-speaker perfection;
this batch has not received an independent native-speaker review.

## Audit files

- [All 680 original targets](remaining_lemmas_target_audit.tsv): dedicated note,
  covered in another retained note, or excluded, with import row references.
- [Sentence audit](remaining_new_lemmas_audit.tsv): each pair, its target,
  matching form, new coverage, and register notes.
- [Exclusions](remaining_lemmas_excluded.tsv): the 53 entries left aside.
- [Coverage comparison](remaining_new_lemmas_coverage.csv): before and after
  evidence for every frequency entry.
- [Validation results](remaining_new_lemmas_validation.json): counts, checksums,
  normalization profile, and check results.

No Anki notes or tags were changed while preparing this batch.

## References used for difficult entries

These references support individual usage decisions; they are not an external
review of the generated sentences.

- The language agency discusses the academic word `nasion` and the more usual
  `bangsa` in [Politik Bahasa Nasional](https://repositori.kemendikdasmen.go.id/3427/1/Politik%20bahasa%20nasional%201.pdf).
- Indonesia's fisheries ministry documents `sero` as fishing equipment in its
  [set-net technical guide catalog](https://perpustakaan.kkp.go.id/knowledgerepository/index.php?search=Search&subject=%22JENIS+ALAT+TANGKAP+IKAN%22).
- University of Bengkulu lists `gelas beker` in its
  [laboratory equipment inventory](https://agriculture.unib.ac.id/bpp/list-equipment/).
- The Ministry of Culture explains historical
  [kooperasi and nonkooperasi](https://esi.kemenbud.go.id/wiki/Kooperasi_dan_Nonkooperasi).
- University research documents the expression
  [gilir bicara](https://repository.unmuhjember.ac.id/14400/).
- Vocational education research uses
  [tata hidang](https://download.garuda.kemdikbud.go.id/article.php?article=461436&title=PENGEMBANGAN+BUKU+AJAR+MATA+PELAJARAN+TATA+HIDANG+PAKET+KEAHLIAN+JASA+BOGA+SEKOLAH+MENENGAH+KEJURUAN&val=9626).
- [EYD spelling guidance](https://ejaan.kemendikdasmen.go.id/eyd/penulisan-kata/kata-turunan/)
  explains attached forms such as `non-` and `ultra-`; inserting spaces merely
  to obtain a token match would not follow that guidance.
