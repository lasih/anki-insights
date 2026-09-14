# Batch 2: 500 more Indonesian sentence pairs

Import **500_new_lemmas_2.txt** in Anki with the **Basic** note type:

- **Front:** Indonesian.
- **Back:** English.
- **Tag:** `new_lemmas_500_batch2`.

Select your Indonesian deck in the import dialog. The file specifies tab-separated
plain text and the two field names. Its five metadata lines are not notes.
The first batch, `500_new_lemmas.txt`, has been preserved.

## Selection and checks

The starting inventory already reflects batch 1. The previous batch is also
explicitly included in the comparison baseline, so none of its assigned targets
are reused. Checks passed for:

- 500 distinct assigned missing lemmas and 500 complete bilingual notes.
- A matching form of the assigned lemma in every Indonesian sentence.
- A new frequency entry in every row, even after all preceding rows in batch 2.
- No duplicate Indonesian fronts within the batch, in batch 1, or in the available
  saved sentence report.
- No loss of existing frequency coverage.

Predicted coverage after import: **1,793 → 2,301 of 2,981 entries**,
or **60.1% → 77.2%**. The batch adds **508 frequency entries**: the 500 assigned
targets plus eight incidental ones. These figures use the saved deck inventory;
refresh the export after importing to measure your actual deck.

## Language review

Each pair was reviewed for grammar, idiomatic phrasing, and matching English
meaning. Indonesian and English may use different sentence structures to convey
the same meaning naturally. The batch includes ordinary conversation, formal
language, and a few technical or literary terms where the source list calls for
them. Register notes in the audit distinguish these uses.

For example, `lo` and `gw` belong to very informal Jakarta-style speech/texting;
`nan` and `engkau` are literary or intimate; `dependen` is an academic term;
`bendung` names a weir. Do not treat these as interchangeable with neutral
vocabulary in every setting. For `riah`, the natural sentence uses **meriah**,
which the current normalizer maps to that target; do not use `riah` by itself.

The proverb **Alah bisa karena biasa** is translated idiomatically as
“Practice makes perfect.” Its sense of overcoming difficulty through repetition
is documented in [the language agency's proverb collection](https://repositori.kemendikdasmen.go.id/26906/1/500%20PEPATAH.pdf).

This is assistant-reviewed material, not independent native-speaker certification.
Automated checks establish vocabulary coverage and import structure; they cannot
prove grammatical or translation perfection.

## Targets replaced

The 18 targets excluded during batch 1 were left aside again. From the next 500
candidates, 17 were replaced with later usable missing entries. The remaining
483 candidates were retained. This avoids forcing a questionable sentence merely
to satisfy a bare target or treating a spelling variant as useful new vocabulary.
The original frequency list and normalizer were not changed.

| Rank in the current missing list | Excluded target | Reason |
| --- | --- | --- |
| 54 | `jenak` | The ordinary form sejenak does not match jenak under this normalizer. |
| 68 | `baring` | The ordinary verb berbaring does not match baring under this normalizer. |
| 148 | `uh` | An ambiguous interjection spelling; preferred a clearer vocabulary target. |
| 157 | `ooh` | An elongated interjection spelling; oh is already a target in this batch. |
| 158 | `aah` | An elongated interjection spelling; ah is already a target in this batch. |
| 159 | `yep` | An English-influenced acknowledgement; preferred a clearer Indonesian vocabulary target. |
| 179 | `selenggara` | The natural verb menyelenggarakan maps to selenggarakan, not selenggara. |
| 201 | `langgan` | The natural form berlangganan does not match langgan under this normalizer. |
| 222 | `damping` | The natural verb mendampingi maps to dampingi, not damping. |
| 224 | `golong` | The natural verb menggolongkan maps to golongkan, not golong. |
| 232 | `iring` | The natural verb mengiringi maps to iringi, not iring. |
| 253 | `bayang` | Replaced the draft rather than force an unusual bare form instead of a more ordinary expression. |
| 281 | `kisar` | The natural form berkisar does not match kisar under this normalizer. |
| 388 | `cemar` | The natural form tercemar does not match cemar under this normalizer. |
| 483 | `kelahi` | The natural form berkelahi does not match kelahi under this normalizer. |
| 489 | `bita` | A technical byte term; preferred a more useful everyday target. |
| 502 | `camil` | The ordinary noun camilan does not match camil under this normalizer. |

Replacement targets, in missing-list order:

`terowongan`, `umbi`, `keripik`, `duo`, `tong`, `bagasi`, `kerang`, `kunyah`, `trio`, `semenanjung`, `enteng`, `panggul`, `gugup`, `ganteng`, `kepiting`, `wc`, `panda`.

The later candidate `cape` was also passed over because it is a conversational
spelling of `capek`, already taught in batch 1. `panda` was selected instead.
Excluded targets remain in the missing list unless other sentences cover them.
No coverage is claimed for an unmatched target.

## After importing

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

Replace the deck name or add `--field` if needed. Neither the deck nor the original
vocabulary files were changed while creating this batch.

## Supporting files

- **500_new_lemmas_2_audit.tsv:** target, original missing-list rank, matching form,
  newly covered vocabulary, register note, and both sentences for every row.
- **500_new_lemmas_2_validation.json:** coverage results, exclusions, normalization
  profile, and input/output checksums.

Import the `.txt` file. The audit and validation files are for reference.
