# Import your 500 new sentences

Import **500_new_lemmas.txt** into Anki. It contains 500 notes:

- **Front:** Indonesian sentence.
- **Back:** natural English translation.
- **Tag:** `new_lemmas_500`.

In Anki, choose **File → Import**, select the text file, select your Indonesian
deck and the **Basic** note type, and check that Front maps to Indonesian and
Back maps to English. The file declares tab separators and plain text, so its
header lines are not cards. This follows [Anki's text-import format](https://docs.ankiweb.net/importing/text-files.html).

## What was checked

Every sentence was reviewed for Indonesian grammar, natural phrasing, and matching
English meaning. Conversational and formal language are used where appropriate to
the target. Register notes are in **500_new_lemmas_audit.tsv**, including regional
addresses such as `Uni` and `Mak`, informal `kalo` and `enggak`, and literary `laksana`.
This is assistant-reviewed material, not an independent native-speaker certification.
The automated checks below verify vocabulary and file structure, not linguistic
perfection.

Against the saved deck inventory used for this batch:

| Check | Result |
| --- | --- |
| Importable notes | 500 |
| Distinct assigned missing lemmas | 500 |
| Every sentence contains its assigned lemma | Pass |
| Every sentence adds a new lemma beyond the earlier rows | Pass |
| Every sentence adds a frequent entry beyond the earlier rows | Pass |
| Duplicate Indonesian fronts within the file | 0 |
| Fronts duplicated in the available saved sentence report | 0 |
| Frequency coverage before | 1,256 / 2,981 (42.1%) |
| Frequency coverage after adding this batch | 1,793 / 2,981 (60.1%) |
| Additional covered frequency entries | 537 |

The 500 designated targets account for 500 entries; other useful words in the
sentences add another 37 entries. Existing coverage is preserved. These are
predictions from your saved vocabulary files, not measurements of a live import.
No Anki notes or original vocabulary files were changed.

## Substitutions in the target list

The file uses **484 of the exact first 500 entries**, plus **16 later missing
lemmas**. This follows the stated default of prioritizing natural sentences after
the clarification question received no answer. The original missing list and
normalization rules were not edited to make the checks pass.

Some entries are bare stems that the current conservative normalizer does not
match to their ordinary derived forms. Others were poor standalone learning
targets. They are not all invalid Indonesian words; for example, `nasion` has
formal uses. The substitutions avoid treating uncommon or misleading forms as
ordinary everyday vocabulary.

| Original missing-list rank | Omitted target | Reason |
| --- | --- | --- |
| 2 | `masing` | The natural form masing-masing is a distinct token under this normalizer; do not teach masing by itself. |
| 54 | `sarap` | The everyday breakfast word sarapan does not cover the bare entry sarap under this normalizer. |
| 70 | `nasion` | A rare formal term; replaced in favor of a more useful natural learning target, rather than teaching it as everyday bangsa. |
| 75 | `kitar` | The draft could not supply a natural general-Indonesian example matching this bare target. |
| 80 | `layan` | The natural verb melayani has the distinct lemma layani under this normalizer. |
| 105 | `kendara` | The natural form berkendara does not match the bare target kendara. |
| 142 | `salur` | The natural verb menyalurkan has the distinct lemma salurkan under this normalizer. |
| 278 | `pupu` | The natural cousin word sepupu is a distinct lemma; do not teach pupu as its ordinary replacement. |
| 301 | `sero` | An uncommon standalone entry; replaced rather than creating a specialist sentence solely to score a match. |
| 302 | `suai` | The natural form sesuai is a distinct lemma under this normalizer. |
| 309 | `lingkung` | The natural form lingkungan is a distinct lemma under this normalizer. |
| 337 | `libat` | The natural verb melibatkan has the distinct lemma libatkan under this normalizer. |
| 358 | `pakat` | The natural form sepakat is a distinct lemma under this normalizer. |
| 359 | `aju` | The natural verb mengajukan has the distinct lemma ajukan under this normalizer. |
| 485 | `ha` | A written abbreviation for hektare; replaced with a lexical learning target. |
| 491 | `jurit` | The ordinary soldier word prajurit is a distinct lemma under this normalizer. |

The replacement targets, kept in missing-list order, are:

`tablet`, `uni`, `maha`, `racun`, `santai`, `rekor`, `top`, `darurat`, `kambing`, `medali`, `cerai`, `kursus`, `deh`, `biji`, `gaul`, `kedelai`.

While scanning the next entries, `person` was also skipped as an unsuitable
standalone target for this batch, and the drafted form for `gilir` failed its
assigned-lemma check. The next usable entry, `kedelai`, was included instead.
The audit records every selected target's original rank so the selection is
fully traceable. Omitted entries remain missing unless other deck sentences cover
them; no extra coverage is claimed for them.

## After importing

Refresh the deck vocabulary and compare it again:

```bash
anki-insights deck-vocabulary --deck "🇮🇩" --language id --normalization lemma
anki-insights missing-words --language id --normalization lemma
```

Replace the deck name or add `--field` if your setup differs. Read the refreshed
missing list to plan the next batch. The predicted coverage assumes the same
baseline deck vocabulary and frequency list recorded in the validation file.

## Supporting files

- **500_new_lemmas_audit.tsv:** one row per card, with its assigned target, original
  missing-list rank, matching word form, newly added vocabulary, register note,
  Indonesian sentence, and English translation. Import the `.txt`, not this audit.
- **500_new_lemmas_validation.json:** counts, coverage results, substitutions,
  normalization version, and checksums identifying the inputs and import file.

The decision to avoid standalone `masing` is consistent with the documented form
[masing-masing](https://balaibahasajateng.kemendikdasmen.go.id/2014/02/pemakaian-kata-masing-masing-dan-tiap-tiap/).
Whether an ordinary form satisfies a particular target was checked directly with
this project's normalizer; related roots were not counted as exact lemma matches.
