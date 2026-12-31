# Australian English advanced deck

Work from the repository root with the English extra installed. The builder reads the published foundation and fixed Australian 10,000. It never writes to Anki or creates audio. Check the live deck with `anki-insights --deck en --compare --dry-run` before starting and before importing. If it differs from the published foundation, reconcile the differences before relying on these counts.

## Start or resume

Run `python scripts/build_advanced_deck.py audit` to resume. Back up the entire local directory `vocabulary/aussie/advanced-draft/` separately because Git ignores it. Keep the batch and review TSVs together. Audit replaces the reports.

For a **fresh** workspace run `python scripts/build_advanced_deck.py init` once. Initial ranking also needs `wordfreq==3.1.1` and the American English dictionary from Debian's wamerican package. All commands accept `--folder PATH`. Init refuses to overwrite an existing folder.

The queue prioritises the list builder's priority words, then frequency rank. Of 6,935 advanced words, the foundation already covers 159. The initial assignments are 2,000, 2,000, 2,000 and 776 words. Each batch counts targets, so a sentence may teach several. If a reviewed sentence also teaches a later target, the later assignments move forward. Always finish the current batch before drafting the next.

## Write and review

1. Take a small group from `reports/batch-01-todo.txt`. Append candidates to `batch-01.tsv` using stable unique IDs across batches. Keep one pair per line with literal tabs between fields.
2. Follow the [deck review guide](../skills/how-to-create-natural-minimal-deck-from-freq-list/SKILL.md). Write a short, complete utterance someone in Australia would actually say, usually 5–10 words. Use natural contractions, Australian spelling and a clear everyday sense. Read it aloud. Remove forced combinations, repetitive openings and invented context. Translate the intent and register into Mexican Spanish. Omit final full stops and use paired Spanish question marks.
3. List space-separated queue words in `targets`. Use `affirmative`, `negative` or `question` in `type`. Negative questions count as questions. Add space-separated grammar labels from `reports/practice.tsv`, a topic and a brief reason for keeping this example. Label each ambiguous pronoun contraction as described below.
4. Review the English, translation and every target meaning separately. Set `english`, `spanish` and `meanings` to `ok` only after those checks. Clear and reassess them after edits. These are editorial decisions. The script cannot verify fluency, translation fidelity or word senses.
5. Run the audit after each group. Compare automatic matches in `reports/review.tsv` with the intended targets. Credit incidental matches only when they genuinely illustrate that meaning. Resolve pending rows. Inspect overflow candidates before removing any. Selection minimises redundant examples across batches and can change after edits. Check `coverage.tsv` for the retained IDs per word.
6. Read the selected pairs together for near duplicates, recurring scenarios, awkward grammar and translation collisions. Check the selected column in `practice.tsv` for variety and `summary.json` for balance. Inspect the example IDs in `contractions.tsv` in context. Aim for many varied examples of common forms. Check `progress.tsv` for zero outstanding words in the current batch and repeat with the next ledger.

## Required approval before publication

Every retained pair needs an editorial check and an independent review of the final wording. Reject news summaries without a conversational setting, past perfect without a recoverable time reference, forced contractions, grammatical errors, and Spanish that changes the meaning or sounds unnatural in Mexico. Rewrite, review the new pair and repeat the audit until every issue is resolved.

Use `reports/review-template-01.tsv` to prepare `review-01.tsv` beside `batch-01.tsv`. Substitute the correct batch number each time. Preserve existing decisions only for unchanged rows. Record distinct editor and reviewer identifiers. An independent reviewer must read both sides of each pair. The editor must also verify the grammar labels and every vocabulary match. Set each field to `pass` only after the corresponding check.

| Field | Required check |
| --- | --- |
| `spoken_au` | Someone in Australia could naturally say this whole line in a specific conversation. |
| `time_context` | The tense and sequence of events are clear on both sides, including implicit past references in reported speech, wishes and conditionals. |
| `contractions` | The speaker would use these forms here. Each expansion fits the sentence. |
| `grammar_checked` | Grammar, agreement, punctuation and the assigned teaching labels are correct. |
| `independent_es_mx` | The second reader checked meaning, register and natural Mexican Spanish against the exact English front. |

The builder checks decisions against the ID, both sides, sentence type, target words and grammar labels. Any change to these fields requires a fresh decision. `reports/pending-01.tsv` identifies unresolved rows. A coverage or selection result alone cannot authorise release. The software verifies recorded decisions and cannot authenticate reviewer identities or judge idiomatic language.

## Grammar and contraction review

Every batch, including the last one, requires four distinct selected examples for each of the 50 [grammar categories](../scripts/build_advanced_deck.py), 62 contractions and 24 tracked uses in the [practice inventory](../src/anki_insights/languages/english_practice.py). Review the IDs in `reports/grammar.tsv` and `reports/contractions.tsv`. A card may illustrate multiple categories. The minimum applies to each category separately. Never force a contraction to fill a gap.

For each contracted personal pronoun followed by *’d*, record the intended *had* or *would* in the grammar field. Remove the apostrophe, lowercase the form and add the expansion. For *he’s*, *she’s* and *it’s*, distinguish *is* from *has*. For *we’d better*, use `wed-better` for the advice construction. Record one tag per occurrence, even if a form repeats. The builder checks the number of labels. Check the actual expansion yourself.

| Example | Tags |
| --- | --- |
| They'd suspended his licence before the crash | `theyd-had` |
| They'd have won the relay with a better start | `theyd-would` |
| I realised she'd left me a voicemail | `shed-had` |
| Do you think she'd prefer roast duck or lamb? | `shed-would` |
| If we'd scored, we'd be top of the ladder | `wed-had wed-would` |
| She's never read the Bible cover to cover | `shes-has` |

Use `whod-did` for *Who’d you talk to about intellectual property yesterday?*, `whod-would` for *Who’d like ham instead of bacon?* and `whod-had` for *I met the baker who’d made that delicious cherry pie*. Check tense anchors, word order, modality and the translation before counting an example. Prefer changing a sentence that already carries essential vocabulary. For multiword constructions, `practice.tsv` lists labelled teaching examples and does not attempt an exhaustive parse.

## Publish each batch

Run `python scripts/build_advanced_deck.py publish-batch --batch 1` from the repository root. Increase the number for each subsequent batch. The command checks the ledgers through that batch, including coverage of the words assigned to each individual ledger. Keep all previously published ledgers unchanged. Review any overflow across batches before publishing. Grammar, contraction and approval checks apply to each retained batch. Sentence balance is checked across the cumulative selection.

The builder writes a standalone import to `data/english/decks/en-AU-to-es/advanced-batches/batch-01.tsv` and updates the adjacent cumulative `en-AU-to-es/advanced.tsv`. It verifies prior batches and preserves the exact order of existing pairs. Rerunning the same publication is safe. Each file has one copy of the six foundation headers with the tag changed to `advanced`. Import the cumulative file once or each new batch once. Importing both repeats the same material.

### Batch 1 audit

The 1,721 foundation pairs plus 1,318 additions cover 5,356 of 10,000 targets. Batch 1 covers all 2,000 assigned words plus 132 from the rest of the queue. The next assignments start at 2,000, 2,000 and 644 before further incidental coverage. Independent offline selection retained all 3,039 pairs with the foundation fixed. Each advanced card contributes at least one unique assigned target.

The final pass revised 512 pairs, including 455 English fronts and 499 Spanish backs. Three independent AI reviewers divided the 1,318 pairs between them and checked revised wording. No human native-speaker certification was obtained. The local review records are in `vocabulary/aussie/advanced-draft/`. The `gate/` subdirectory includes the individual decisions, previous import, changes, target examples and a practice page. If you imported an earlier revision, reconcile changed fronts before importing again. Anki uses the front as the first matching field.

Editorial counts are 440 affirmatives, 439 negatives and 439 questions. Two uses of *hardly* carry negative meaning. *I'm aiming for fluency, not perfection* is an affirmative statement. These three decisions explain the difference from the automatic polarity labels. Of the 1,318 English fronts, 1,225 contain 5–10 space-separated words. The remaining 93 contain 11–15 words, including sentences with explicit time cues. A few cards teach strong language or sensitive vocabulary from the list.

All tracked categories meet the four-example minimum. *They’d* occurs on 13 cards, with nine examples of *had* and five of *would*. The relay sentence uses both meanings. *She’d* occurs on ten cards, five for each meaning. *Who’d* has four examples each of *did*, *had* and *would*.

### Batch 2 audit

The [second batch](../data/english/decks/en-AU-to-es/advanced-batches/batch-02.tsv) adds 1,771 cards covering all 2,000 assigned targets and 37 more from later batches. After Batch 2 the cumulative advanced file contained 3,089 pairs. Combined with the unchanged foundation, 4,810 cards covered 7,393 targets. That left 2,607 targets.

The independent offline selection retained all 1,771 additions on their own and all 4,810 cards together. Every new card contributes at least one unique assigned target. The solver found an exact minimum within the candidate pool. The matcher now recognises *bated* in *with bated breath* as an inflection of *bate*. The word lists are unchanged.

The new batch has 590 affirmative statements, 590 negatives and 591 questions. The editorial negative count includes *hardly*, *rarely* and *barely*. Of the 1,771 fronts, 1,686 have 5–10 words, 17 have four and 68 have 11–14. All 50 grammar categories, 62 contractions and 24 tracked uses have at least four distinct retained examples. *They’d* appears on eight cards, four each for *had* and *would*. *She’d* appears on nine cards, four for *had* and five for *would*. *Who’d* has five examples of *did*, four of *had* and six of *would*.

Three AI reviewers divided the batch between them, then swapped sections for a second pass. They checked the spoken Australian English and Mexican Spanish, including the tense sequence and contraction meanings. No human native-speaker review was performed. The revision changed 231 pairs, with 117 English fronts and 211 Spanish backs edited. Another 50 cards received grammar label changes only. The new setting for *bronco* also covers *rodeo*. Some cards cover strong language, sexual health and violence.

The local revision records are in `vocabulary/aussie/advanced-draft/b2-super/`. Open `review.html` for the before-and-after comparison and `practice.html` for examples by construction. The folder also contains `ledger.tsv`, `target-examples.tsv` and `comparison.tsv`. The parent directory’s `review-02.tsv` records decisions for the exact published wording. If you imported the earlier version, reconcile the 117 changed fronts using `changes.tsv` before reimporting. Anki can treat a changed first field as a new note.

### Batch 3 and 4 audits

[Batch 3](../data/english/decks/en-AU-to-es/advanced-batches/batch-03.tsv) covers all 2,000 assigned words plus *barefoot*, *bustle*, *embroider* and *reddish*. [Batch 4](../data/english/decks/en-AU-to-es/advanced-batches/batch-04.tsv) covers the last 603. The original word lists, foundation and first two imports are unchanged.

| Batch | Pairs | Affirmative | Negative | Question | Targets covered so far |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 | 1,917 | 639 | 639 | 639 | 9,397 |
| 4 | 603 | 201 | 201 | 201 | 10,000 |

Two rounds of AI review checked the English, Mexican Spanish and target meanings. Reviewers checked revised wording again, including contractions and time references. The review changed 175 pairs in Batch 3 and 53 in Batch 4. No human native-speaker review was performed.

Each advanced batch has at least four distinct examples of every tracked grammar category, contraction and contraction meaning. The counts below separate *had* and *would* in that order. For *who’d* they separate *did*, *had* and *would*.

| Batch | They’d | She’d | Who’d |
| --- | ---: | ---: | ---: |
| 3 | 6 / 4 | 6 / 7 | 7 / 5 / 7 |
| 4 | 5 / 4 | 5 / 4 | 4 / 5 / 5 |

The local folder `vocabulary/aussie/advanced-draft/finish/` contains `ledger3.tsv` and `ledger4.tsv` with the review decisions. Open `coverage.html` to search the 10,000 targets and see one example per word. The four `practice-*.html` pages group cards by construction. The file `comparison.tsv` shows contraction counts across the foundation and all four batches.

## Verify the completed deck

The [cumulative advanced import](../data/english/decks/en-AU-to-es/advanced.tsv) contains 5,609 pairs in batch order. The independent offline check retained all 7,330 pairs with the foundation fixed. This is the exact minimum within the reviewed candidate pool. It found no missing targets, duplicate fronts or backs, or unresolved reviews. The combined editorial counts are 2,443 affirmatives, 2,443 negatives and 2,444 questions.

Run `python scripts/build_advanced_deck.py export` after the final editorial pass. Export requires full coverage, no pending rows or exact duplicate selected sides, and advanced sentence type counts within one of each other. The same approval and practice requirements apply to the final export. Prefer an extra affirmative when rounding to complement the foundation's 573 affirmatives, 574 negatives and 574 questions.

The output is a new `advanced.tsv` with the foundation's Anki headers and the advanced tag. Existing exports are protected from overwrite. Verify the combined deck offline before import. Keep the foundation and advanced files separate.
