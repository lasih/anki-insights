---
name: how-to-create-natural-minimal-deck-from-freq-list
description: Build, review or rebalance an Anki sentence deck from its own frequency list and missing words. Use for the Aussie deck method, native translations, grammar practice and verified minimal word coverage in English, Spanish or Indonesian.
---

# How to create a natural minimal deck from a frequency list

The learner should be able to say every front aloud in a real conversation. **Reject a sentence you wouldn't confidently teach**, even if it fills the last vocabulary gap or makes the totals perfect. Find another situation for that word.

Aim for complete coverage in the smallest verified selection, with roughly equal practice of affirmatives, negatives and questions. Check the selection and the whole deck separately. The solver optimises word coverage. You supply the judgement about meaning, naturalness and useful grammar.

## 1. Establish the baseline

- Use only the requested live deck, its configured `frequent_words.txt` and its own `CODE_missing.txt` if available. Write original examples. Keep incidental words needed for normal speech. Avoid borrowing from other decks, external sentence banks or older exports.
- In the Anki Insights project, resolve the deck name and profile in `workflow.json` and the list through `word-lists.json`. Read the relevant section of [language guidance](references/languages.md) before drafting. The Aussie deck uses Australian English fronts and Spanish backs. For another deck, check its existing direction, dialect and register. Ask only if the intended pairing remains unclear.
- Take a fresh [snapshot](references/anki.md) of all notes and cards in the exact deck, including suspended, protected and overflow notes. Respect the learner's latest minimisation and deduplication. Never restore removed notes from stale files. If working offline from a supplied snapshot, identify it as such.
- Run the offline audit below. Save the original missing report and compare it with the freshly computed gaps in both directions. Use current matches to decide what still needs work. Check the number of source entries against the distinct targets after language processing. Document merged entries.

## 2. Read every pair

Keep a review ledger keyed by note ID. Work in manageable batches, recording the original pair, proposed pair, decision, reason, sentence type and practice forms. Mark each pair reviewed only after reading both sides. Reconcile IDs with the snapshot so skipped rows, including overflow, are visible.

1. Imagine the speaker, listener and situation. Would someone say this unprompted? Is the collocation ordinary, the word order idiomatic and the thought complete? Prefer one memorable event, request or observation. Remove filler, dangling context, textbook definitions and lists of unrelated targets.
2. Keep good sentences. Repair the smallest thing that sounds wrong. Preserve the learning point and meaning of reviewed notes. Use a fresh candidate if a new situation would turn a familiar card into an unrelated lesson.
3. Choose the most natural spoken form for this situation. Use contractions where a speaker would. Keep full forms when stress, contrast or sentence position calls for them. The Aussie deck often works well at 5–10 words. Let each language set its own length.
4. Translate what the speaker means. Check the person, number, time, aspect, polarity, level of certainty, politeness and implied relationship. Read the back on its own, then try recalling the front from it. Resolve ambiguous cues and accidental duplicate translations.
5. Omit the final full stop **on both sides**. Keep meaningful commas, apostrophes, accents, question marks and exclamation marks, including Spanish opening marks. Keep study fields free of labels, alternatives and grammar commentary.

## 3. Cover gaps while diversifying practice

Read each note's `depends_on_note` before rewriting it. These are targets that would fall below the required count if that note left the selection. Give scarce words priority. Combine targets when they naturally occur together. Try a better version of an existing sentence first, then add a candidate when necessary.

For example, *I hadn't locked the door when you called* teaches a past perfect negative with a clear past reference. The back is *No había cerrado la puerta con llave cuando llamaste*. The phone call gives the tense a purpose. Use that approach for missing constructions instead of swapping auxiliaries through a fixed template.

- Count direct questions first, including negative questions and tags. Count negative statements and prohibitions next. Put the remaining statements and positive commands in the affirmative group. Track negative questions and tags separately as overlapping subsets.
- Aim for thirds, within one note where natural. Check for overused openings, subjects, topics, question words and verbs. Give each important construction several different everyday contexts where possible. Avoid making all questions yes/no questions or expressing every negative with the same auxiliary.
- Maintain a table of forms with baseline and draft counts for both the full and retained sets, plus example IDs. Cross-check person, time or aspect, mood, polarity, voice and communicative purpose. A contraction count alone cannot show whether learners practise both meanings of *I'd*. Check ambiguous cases in context.
- For Australian English, audit the foundation, each new retained batch on its own and the cumulative deck. Apply the [contracted form review](references/languages.md#contracted-form-review) before approving a batch. Read the pairs again after changes and correct stale grammar labels. Never infer that coverage, balance or a passing test establishes grammatical correctness.
- Work on gaps in the retained set first. If a form keeps disappearing into overflow, find an essential note where that form fits the situation. Recheck the translation and all dependent targets. Never use protection tags, forced negatives or filler cards to engineer a ratio.

### Mandatory release checks for Australian English

Block the batch if any retained pair fails any check or lacks a decision. A reviewer independent of the editor must read every final pair and check Mexican Spanish against the English. Record the editor and reviewer, exact wording, targets, sentence type and grammar tags. Reopen changed material and obtain a fresh decision before release. Never infer approval from a script or batch score.

1. Identify a plausible speaker, listener and reason to say the whole sentence in everyday Australia. Rewrite headlines, impersonal summaries, stiff translations and forced clusters of targets. Use genuine work or study conversations for specialised vocabulary.
2. Check grammatical accuracy and the sequence of events. Every past perfect, including a continuous or contracted form, needs a recoverable past reference, reported event, wish or counterfactual. Confirm that the Spanish conveys the same sequence.
3. Expand each contraction aloud in context. Reject unnatural reductions, wrong auxiliaries and misplaced stress. Rework the situation when a quota would force the wrong wording.
4. Check the Spanish independently for meaning, tense, person, certainty, register and idiomatic Mexican usage. Resolve every objection against the actual final wording.
5. Require four distinct retained examples per tracked construction, contraction and tracked expansion in each advanced batch, including the last one. Check each label against its example. Previous batches, repeated tags and overflow cannot fill a shortfall.

In this repository follow `docs/advanced.md` and use the advanced builder for publication. Its pending review report and form counts supplement the offline audit below.

## 4. Test each draft offline

Run [audit.py](scripts/audit.py) from the project root using the project's Python environment. It reads `workflow.json` by default and accepts `--config FILE`. This Spanish example assumes a local installation and a snapshot in `vocabulary/es-run/`.

```bash
source .venv/bin/activate
skill="${CODEX_HOME:-$HOME/.codex}/skills/how-to-create-natural-minimal-deck-from-freq-list"
run=vocabulary/es-run
python "$skill/scripts/audit.py" es "$run/notes.json" "$run/cards.json" "$run/baseline"
python "$skill/scripts/audit.py" es "$run/draft.json" "$run/cards.json" "$run/pass-01"
```

For the repository copy, set `skill=skills/how-to-create-natural-minimal-deck-from-freq-list`. Change the deck code and run folder together. Each output directory must be new. Use JSON arrays of AnkiConnect `notesInfo` and `cardsInfo` results. Copy the notes for the draft, preserving IDs, tags and card links. Give new candidates unique temporary integer IDs above existing IDs, empty `cards` and `tags` arrays, and the same nested field structure. For a wholly new draft the cards file can contain `[]`.

The helper runs the project's `FrequencyPlan` locally. It prints selection statistics and provisional sentence counts, and writes these files.

| File | How to use it |
| --- | --- |
| `audit.tsv` | Read all pairs, check repeated fields, punctuation, sentence labels and essential targets. Keep manual decisions separately so another pass preserves them. |
| `forms.tsv` | Compare distinct front counts, including zeroes. For English check the practice minimum and shortfall. Expand ambiguous auxiliaries with the retained IDs and fronts in `form-examples.tsv`. Review multiword constructions separately. |
| `plan.jsonl` | Inspect the summary, each note's matches, selection reason, dependencies and warnings. |
| `missing.txt` | Review uncovered targets. Also check `shortfalls` when the required count exceeds one. |

Treat automatic labels as suggestions. Inspect the target in its sentence, especially matches supplied by a single note, ambiguous lemmas and regional variants. For each target identify at least one selected example that actually teaches it. A match for *bear* from *born* alone would be a poor lesson in *bear*. Try *I can't bear the smell of sour milk*.

Re-run after edits, removals and additions. Drop redundant new candidates, keep existing overflow history, and repeat until the draft stabilises. Independently audit the selected notes with only their linked cards. Confirm every required target survives, every unprotected retained note contributes needed coverage, and the grammar distribution still works. Report unresolved gaps honestly. Keep lists and matching rules intact.

## 5. Finish and verify

- For a draft or review, deliver the proposed selection and findings offline. For authorised live changes, follow [the Anki procedure](references/anki.md) and verify again using actual note IDs.
- Save a UTF-8 two-column selected TSV, a review ledger for **all** notes and a coverage table with each original target, its matched form, distinct selected note count, example pair and note ID. Flag uncertain meanings. Keep drafts, backups, audit reports and learner history under the ignored `vocabulary/` directory.
- For practice, group retained pairs by form in a TSV or local HTML page. Include counts, examples and verified Anki searches. Allow the translation to be shown first for recall without creating reverse cards.
- Report the full and retained totals, changed and new notes, overflow, coverage numerator and denominator, shortfalls, outstanding issues, sentence mix and underrepresented forms. State whether the solver found an exact minimum for this candidate pool and constraints or used a greedy approximation. Distinguish automatic coverage from linguistic review. Never promise that a numerical score proves native usage.

## 6. Preserve a verified foundation

In Anki Insights, save the finished import at `data/<language>/decks/<front>-to-<back>/foundation.tsv`, alongside the study language's existing `sources/` folder. Use language codes with the relevant locale, as in `data/english/decks/en-AU-to-es/foundation.tsv`. Keep the filename stable across revisions. Verify that the Anki headers include the correct deck, note type, fields and `#tags:foundation`, and compare every pair with the verified selection. Keep note IDs and scheduling data out of this Git-tracked file.

Use `#html:true` for the prepared TSV and keep apostrophes literal so contractions remain readable in AnkiDroid's editor. Follow the [field encoding guidance](references/anki.md) for plain sentences and test the stored fields after import.

For a foundational deck, finish with a versioned snapshot and an explicit membership check. Read the effective `priority_tags` switches in the workflow and deck entry. Both `foundation` and `protected` default to enabled. Respect opt-outs. A new deck's audit must demonstrate independent coverage and minimality before locking any notes. For an existing foundation, audit a separate offline copy without priority constraints when measuring redundancy.

When authorised to establish the core, tag only the verified selected IDs with `foundation`. Record the original IDs, exact pairs, coverage, grammar counts and a scheduling-inclusive backup. Verify membership and both workflow previews after tagging. Check the [live procedure](references/anki.md) for readback. A later review may suggest corrections, but routine additions must leave foundation content and membership intact. Make any revision a deliberate new version.

Use `protected` for supplementary learning value when requested. It keeps notes through both selection methods. Field regeneration skips enabled foundation notes only. Keep the existing minimisation-only `freq_word_protected` separate. Never promote an entire evolving deck, or assume a previously exported note ID still identifies the same pair after reimport.
