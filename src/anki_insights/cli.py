import argparse
import sys

from . import anki
from .config import load_workflow
from .flip import plan_flip
from .languages import PLAIN
from .runner import run_workflow
from .setup import init_workflow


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
            number = int(input(prompt))
            if not 1 <= number <= len(names):
                raise ValueError(f"Choose a deck number from 1 to {len(names)}")
            return names[number - 1]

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


def parser(workflow=None):
    workflow = workflow or load_workflow()
    p = argparse.ArgumentParser(description=workflow.description(), allow_abbrev=False)
    p.add_argument(
        "--deck",
        choices=["all", *workflow.decks],
        help="Select one deck to skip flipping (default: all)",
    )
    p.add_argument(
        "--flip",
        nargs=2,
        metavar=("SOURCE", "TARGET"),
        help="Add missing reversed phrases using aliases or exact deck names",
    )
    p.add_argument(
        "--dry-run", action="store_true", help="Preview changes without writing"
    )
    p.add_argument(
        "--output", default="vocabulary", help="Output directory (default: vocabulary)"
    )
    p.add_argument(
        "--config",
        help="Workflow JSON or deck-name overrides (default: local workflow.json)",
    )
    p.add_argument(
        "--init",
        action="store_true",
        help="Choose decks and create a new workflow file",
    )
    p.add_argument(
        "--menu", action="store_true", help="Open the menu with the selected workflow"
    )
    p.add_argument(
        "--compare", action="store_true", help="Compare all configured word lists"
    )
    p.add_argument(
        "--word-lists",
        metavar="FILE",
        help="Override the list configuration for --compare",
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
    bootstrap = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    bootstrap.add_argument("--config")
    bootstrap.add_argument("--init", action="store_true")
    config, remaining = bootstrap.parse_known_args()
    try:
        if config.init:
            if remaining:
                bootstrap.error("--init accepts only --config FILE")
            init_workflow(config.config)
            return
        workflow = load_workflow(config.config)
    except (OSError, ValueError, anki.AnkiError) as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    p = parser(workflow)
    args = p.parse_args()
    if args.menu and (
        args.deck
        or args.dry_run
        or args.compare
        or args.flip
        or any(getattr(args, f"compare_{code}") for code in workflow.decks)
    ):
        p.error("Use --menu separately from run options.")
    if (len(sys.argv) == 1 or args.menu) and workflow.decks:
        print(
            f"Anki Insights\n{workflow.description()}\n"
            "1. Run all decks\n"
            "2. Preview all decks\n"
            "3. Compare word lists and run all decks\n"
            "4. Flip cards between decks\n"
            "5. Quit"
        )
        choice = input("Choose [1-5]: ").strip()
        if choice != "3":
            args.word_lists = None
        if choice == "5":
            return
        if choice == "4":
            raise SystemExit(run(args, interactive_flip=True, workflow=workflow))
        if choice not in {"1", "2", "3"}:
            p.error("Choose 1, 2, 3, 4 or 5")
        args.dry_run = choice == "2"
        args.compare = choice == "3"
    raise SystemExit(run(args, workflow=workflow))
