"""Validate a workflow, sync its pairs, then maintain each selected deck."""

import sys
from pathlib import Path

from . import anki
from .config import (
    EXPORT_VOCABULARY,
    MINIMIZE,
    REGENERATE_NOTE_FIELDS,
    UPDATE_DUPLICATE_TAGS,
    Workflow,
    check_input_paths,
    resolve_lists,
)
from .flip import sync_pair
from .workflows import EmptyDeckError, compare, process


def needs_maintenance(workflow, deck, comparisons):
    return (
        deck.code in comparisons
        or bool(workflow.steps & {UPDATE_DUPLICATE_TAGS, EXPORT_VOCABULARY})
        or (
            REGENERATE_NOTE_FIELDS in workflow.steps
            and deck.rules.generated_field is not None
        )
    )


def prepare(workflow, selected, compare_all, word_lists, overrides, output):
    if not str(output).strip():
        raise ValueError("--output needs a directory path")
    if not workflow.decks:
        raise ValueError(
            "No workflow selected. Use --config FILE --save-default to import one, "
            "--init to choose decks or --config FILE to run once."
        )
    codes = list(workflow.decks) if selected in (None, "all") else [selected]
    if selected not in (None, "all") and selected not in workflow.decks:
        raise ValueError(f"Unknown deck code: {selected}")
    selected_codes = set(codes)
    for code in overrides:
        if code not in selected_codes:
            raise ValueError(f"--compare-{code} cannot be used with --deck {selected}")

    sources, inputs = resolve_lists(workflow, codes, overrides, compare_all, word_lists)
    exports = codes if EXPORT_VOCABULARY in workflow.steps else ()
    check_input_paths(
        inputs, output, exports, sources, codes if MINIMIZE in workflow.steps else ()
    )
    for path in sources.values():
        if not Path(path).expanduser().is_file():
            raise ValueError(f"Word list not found: {path}")
    for code in codes:
        deck = workflow.decks[code]
        if needs_maintenance(workflow, deck, sources):
            deck.rules.check_dependencies(
                deck.language,
                compare=code in sources,
                fields=REGENERATE_NOTE_FIELDS in workflow.steps,
            )
    # Parse all requested sources before a flip can change either deck.
    comparisons = {
        code: compare(path, workflow.decks[code].language)
        for code, path in sources.items()
    }
    if MINIMIZE in workflow.steps:
        for code in codes:
            if not comparisons.get(code):
                raise ValueError(f"Empty frequent-word list for {code}")
    return codes, comparisons


def sync_decks(workflow, codes, dry_run):
    synced, skipped = {}, set()
    codes = set(codes)
    for a, b in workflow.flip_pairs:
        if a not in codes or b not in codes:
            continue
        left, right = workflow.decks[a], workflow.decks[b]
        first, second = left.name, right.name
        try:
            notes, counts = sync_pair(
                first,
                second,
                dry_run,
                profiles={first: left.rules, second: right.rules},
                generate_fields=REGENERATE_NOTE_FIELDS in workflow.steps,
            )
            synced.update(notes)
            action = "to create" if dry_run else "created"
            print(f"Flip {first} → {second}: {counts[second]} {action}")
            print(f"Flip {second} → {first}: {counts[first]} {action}")
        except (anki.AnkiError, ValueError) as exc:
            print(
                f"Flip failed, skipping {left.label} and {right.label} maintenance: {exc}",
                file=sys.stderr,
            )
            skipped.update((a, b))
    return synced, skipped


def print_summary(result, dry_run, generated, target_count=0):
    print(f"  {result['notes']} notes, {result['words']} unique vocabulary items")
    suffix = " after changes" if dry_run else ""
    if result["duplicates"] is not None:
        changes = (
            f"{result['tagged']} to tag, {result['untagged']} to untag"
            if dry_run
            else f"{result['tagged']} tagged, {result['untagged']} untagged this run"
        )
        print(f"  Duplicate notes{suffix}: {result['duplicates']} ({changes})")
    if generated:
        action = "to update" if dry_run else "updated this run"
        print(
            f"  {generated.name}{suffix}: {result['field_ready']}/{result['notes']} notes "
            f"({result['field_updates']} {action})"
        )
    if freq := result.get("frequency"):
        method = "exact" if freq["exact"] else "greedy"
        print(
            f"  Frequent words: {freq['covered']}/{freq['targets']} covered "
            f"({freq['covered'] / freq['targets']:.2%})"
        )
        if freq["shortfalls"]:
            print(
                f"  {len(freq['shortfalls'])} words occur on fewer than "
                f"{freq['minimum_coverage']} notes"
            )
        print(
            f"  Selected {freq['selected']}/{result['notes']} notes ({method}), "
            f"{freq['mandatory']} mandatory, {freq['protected']} protected (including {freq['foundation']} foundation and {freq['advanced']} advanced)"
        )
        print(
            f"  Overflow: {freq['overflow']} ({freq['overflow'] / result['notes']:.1%}), review: {freq['review']}, "
            f"tag changes: {freq['tag_changes']}"
        )
    elif target_count and result["missing"] is not None:
        covered = target_count - result["missing"]
        print(
            f"  Word list: {covered}/{target_count} covered ({covered / target_count:.2%})"
        )
    if result["missing"] is not None:
        print(f"  {result['missing']} missing words")
    for problem in result["problems"]:
        print(f"  Review: {problem}")


def run_workflow(
    workflow: Workflow,
    *,
    selected=None,
    compare_all=False,
    word_lists=None,
    overrides=None,
    output="vocabulary",
    dry_run=True,
):
    """Run a complete workflow. Input errors raise before any changes to Anki."""
    codes, comparisons = prepare(
        workflow, selected, compare_all, word_lists, overrides or {}, output
    )
    if dry_run:
        print("Preview only. No changes will be saved.")
    if comparisons or EXPORT_VOCABULARY in workflow.steps:
        print(f"Report directory: {Path(output).expanduser().resolve()}")
    synced, skipped = sync_decks(workflow, codes, dry_run)
    if (
        not synced
        and not skipped
        and not any(
            needs_maintenance(workflow, workflow.decks[code], comparisons)
            for code in codes
        )
    ):
        print("No actions selected. Check the workflow steps, flip pairs or --compare.")
        return 0
    failed = bool(skipped)
    for code in codes:
        deck = workflow.decks[code]
        if code in skipped or not needs_maintenance(workflow, deck, comparisons):
            continue
        print(f"\n{deck.label} ({deck.name})", flush=True)
        try:
            result = process(
                deck.name,
                deck.language,
                output,
                dry_run,
                notes=synced.pop(deck.name, None),
                export_code=code,
                steps=workflow.steps,
                frequency_selection=workflow.frequency_selection,
                priority_tags=deck.priority_tags,
                source_words=comparisons.get(code),
            )
            print_summary(
                result,
                dry_run,
                deck.rules.generated_field
                if REGENERATE_NOTE_FIELDS in workflow.steps
                else None,
                target_count=len(comparisons.get(code, ())),
            )
        except EmptyDeckError:
            print("  Empty deck. Skipped maintenance and kept existing reports.")
            if code in comparisons:
                print(f"  {len(comparisons[code])} missing words")
        except (anki.AnkiError, OSError, ValueError) as exc:
            print(f"  Error: {exc}", file=sys.stderr)
            failed = True
    return int(failed)
