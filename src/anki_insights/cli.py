import argparse
import sys
from dataclasses import replace

from . import anki
from .config import (
    EXPORT_VOCABULARY,
    LOCAL_CONFIG,
    MINIMIZE,
    REGENERATE_NOTE_FIELDS,
    UPDATE_DUPLICATE_TAGS,
    Workflow,
    load_workflow,
)
from .flip import plan_flip
from .languages import PLAIN
from .runner import run_workflow
from .setup import init_workflow, save_default


def run_flip(workflow, pair, dry_run, interactive):
    decks = {
        code: deck.name for code, deck in workflow.decks.items()
    } | workflow.aliases
    if interactive:
        names = anki.call("deckNames")
        labels = {d.name: d.label for d in workflow.decks.values()}
        labels.update({name: alias for alias, name in workflow.aliases.items()})
        for i, name in enumerate(names, 1):
            label = f" ({labels[name]})" if name in labels else ""
            print(f"{i}. {name}{label}")

        def choose(prompt):
            number = input(prompt).strip()
            if not number.isdecimal() or not 1 <= int(number) <= len(names):
                raise ValueError(f"Choose a deck number from 1 to {len(names)}")
            return names[int(number) - 1]

        source = choose("From deck number: ")
        target = choose("To deck number: ")
    else:
        source, target = (decks.get(name, name) for name in pair)

    print(f"Flip {source} → {target}", flush=True)
    rules = next(
        (deck.rules for deck in workflow.decks.values() if deck.name == target), PLAIN
    )
    plan = plan_flip(source, target, rules.default_model)
    print(
        f"  {len(plan.additions)} to create ({plan.model}), "
        f"{plan.existing} already present, {plan.repeated} repeated, "
        f"{plan.empty} with an empty side"
    )
    if dry_run or not plan.additions:
        return
    if interactive and input("Create these notes? [y/N] ").strip().lower() not in {
        "y",
        "yes",
    }:
        print("No changes made.")
        return
    print(f"  Created {len(plan.apply())} notes in {target}")


def run(args, interactive_flip=False, *, workflow=None):
    overrides = {
        key.removeprefix("compare_"): value
        for key, value in vars(args).items()
        if key.startswith("compare_") and value is not None
    }
    try:
        workflow = workflow or load_workflow(args.config)
        if args.minimize:
            if args.flip or interactive_flip:
                raise ValueError("Use --minimize separately from --flip")
            workflow = replace(workflow, steps=frozenset({MINIMIZE}), flip_pairs=())
        if args.flip or interactive_flip:
            if args.deck or args.compare or args.word_lists is not None or overrides:
                raise ValueError("Run --flip separately from --deck and comparisons")
            try:
                run_flip(workflow, args.flip, args.dry_run, interactive_flip)
            except (anki.AnkiError, ValueError) as exc:
                print(f"Flip error: {exc}", file=sys.stderr)
                return 1
            return 0
        return run_workflow(
            workflow,
            selected=args.deck,
            compare_all=args.compare,
            word_lists=args.word_lists,
            overrides=overrides,
            output=args.output,
            dry_run=args.dry_run,
        )
    except (OSError, ValueError) as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 1


def setup_parser():
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument(
        "--config",
        help="Workflow JSON or deck-name overrides (default: local workflow.json)",
    )
    setup = p.add_mutually_exclusive_group()
    setup.add_argument(
        "--init",
        action="store_true",
        help="Choose decks and create a new workflow file",
    )
    setup.add_argument(
        "--save-default",
        action="store_true",
        help="Create workflow.json from --config FILE without running Anki",
    )
    return p


def workflow_source(workflow):
    if not workflow.inputs:
        return ""
    source = f"Workflow file: {workflow.inputs[-1].resolve()}"
    if len(workflow.inputs) > 1:
        source += f"\nDeck name overrides: {workflow.inputs[0].resolve()}"
    return source


def parser(workflow=None):
    workflow = workflow or load_workflow()
    p = argparse.ArgumentParser(
        parents=[setup_parser()],
        description=f"{workflow_source(workflow)}\n{workflow.description()}".strip(),
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Default maintenance steps (use [] for none)\n"
            f"  {UPDATE_DUPLICATE_TAGS:<24} Add or remove !DUPLICATED tags\n"
            f"  {REGENERATE_NOTE_FIELDS:<24} Rebuild fields from Front (Mandarin Pinyin)\n"
            f"  {EXPORT_VOCABULARY:<24} Write unique words to CODE_words.txt\n"
            f"Optional step: {MINIMIZE} replaces duplicate tagging.\n"
            "Use flip_pairs for automatic reverse notes and --compare for missing words."
        ),
    )
    p.add_argument(
        "--deck",
        choices=["all", *workflow.decks],
        help="Select one deck to skip flipping (default: all)",
    )
    p.add_argument(
        "--flip",
        nargs=2,
        metavar=("SOURCE", "TARGET"),
        help="Create missing reverse notes in one direction, skipping maintenance",
    )
    p.add_argument(
        "--dry-run", action="store_true", help="Preview changes without writing"
    )
    p.add_argument(
        "--output", default="vocabulary", help="Output directory (default: vocabulary)"
    )
    p.add_argument(
        "--menu", action="store_true", help="Open the menu with the selected workflow"
    )
    p.add_argument(
        "--minimize",
        action="store_true",
        help="Select notes covering frequent words and tag overflow, skipping other steps and flips",
    )
    p.add_argument(
        "--compare",
        action="store_true",
        help="Also write CODE_missing.txt for each selected deck",
    )
    p.add_argument(
        "--word-lists",
        metavar="FILE",
        help="Override the list configuration for --compare or --minimize",
    )
    for lang in workflow.decks:
        p.add_argument(
            f"--compare-{lang}",
            metavar="FILE",
            help=f"Compare a word list with {workflow.decks[lang].label}",
        )
    return p


def main():
    # The selected workflow defines --deck choices and --compare-CODE flags.
    bootstrap = setup_parser()
    config, remaining = bootstrap.parse_known_args()
    try:
        if config.init or config.save_default:
            if remaining:
                option = "--init" if config.init else "--save-default"
                bootstrap.error(f"{option} accepts only --config FILE")
            if config.init:
                init_workflow(config.config)
            else:
                save_default(config.config)
            return
        try:
            workflow = load_workflow(config.config)
        except (OSError, ValueError) as exc:
            if not {"--help", "-h"}.intersection(remaining):
                raise
            print(f"Showing general help. Cannot load workflow: {exc}", file=sys.stderr)
            parser(Workflow.empty()).print_help()
            return
        run_selected(workflow)
    except EOFError:
        print(
            "Input closed. Use --dry-run for a non-interactive preview.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        print("\nInterrupted. Preview again before applying changes.", file=sys.stderr)
        raise SystemExit(130) from None
    except (OSError, ValueError, anki.AnkiError) as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


def run_selected(workflow):
    p = parser(workflow)
    args = p.parse_args()
    if args.menu and (
        args.deck
        or args.dry_run
        or args.minimize
        or args.compare
        or args.flip
        or any(getattr(args, f"compare_{code}") is not None for code in workflow.decks)
    ):
        p.error("Use --menu separately from run options.")
    if not workflow.decks and (
        args.menu or (len(sys.argv) == 1 and sys.stdin.isatty())
    ):
        print(
            "Create workflow.json from an existing config, or use --init to choose decks."
        )
        source = input("Config file (Enter to quit): ").strip()
        if source:
            save_default(source)
        return
    if source := workflow_source(workflow):
        print(source, flush=True)
    if args.word_lists:
        print(f"Word list override: {args.word_lists}", flush=True)
    if (len(sys.argv) == 1 or args.menu) and workflow.decks:
        can_save = args.config and not LOCAL_CONFIG.exists()
        print(
            f"Anki Insights\n{workflow.description()}\n"
            "1. Run workflow on all decks\n"
            "2. Preview workflow without saving changes\n"
            "3. Run workflow and write missing-word reports\n"
            "4. Create reverse notes in one direction\n"
            "5. Quit"
        )
        if can_save:
            print("6. Save selected config as workflow.json")
        choice = input("Choose [1-6]: " if can_save else "Choose [1-5]: ").strip()
        if can_save and choice == "6":
            save_default(args.config)
            return
        if choice == "5":
            return
        if choice == "4":
            args.word_lists = None
            raise SystemExit(run(args, interactive_flip=True, workflow=workflow))
        if choice not in {"1", "2", "3"}:
            p.error("Choose one of the listed numbers")
        args.dry_run = choice == "2"
        args.compare = choice == "3" or (args.dry_run and args.word_lists is not None)
    raise SystemExit(run(args, workflow=workflow))
