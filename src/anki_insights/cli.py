import argparse
import json
import sys
from pathlib import Path

from .anki import AnkiError
from .workflows import check_input_paths, process

DEFAULTS = {"en": "🇦🇺", "id": "🇮🇩", "zh": "🇨🇳"}
NAMES = {"en": "English", "id": "Indonesian", "zh": "Mandarin"}


def run(args):
    try:
        configured = (
            json.loads(Path(args.config).read_text(encoding="utf-8"))
            if args.config
            else {}
        )
        if not isinstance(configured, dict) or set(configured) - set(DEFAULTS):
            raise ValueError("Config must contain only en, id, and zh deck names")
        decks = DEFAULTS | configured
        if not all(isinstance(name, str) and name.strip() for name in decks.values()):
            raise ValueError("Deck names must be nonempty strings")
        if len(set(decks.values())) != len(decks):
            raise ValueError("Each language must use a different deck")
        lists = {}
        if args.compare:
            lists_file = Path(args.word_lists).expanduser().resolve()
            lists = json.loads(lists_file.read_text(encoding="utf-8"))
            if not isinstance(lists, dict) or set(lists) != set(DEFAULTS):
                raise ValueError("Word-list config must contain en, id, and zh paths")
            if not all(
                isinstance(path, str) and path.strip() for path in lists.values()
            ):
                raise ValueError("Word-list paths must be nonempty strings")
            lists = {
                lang: lists_file.parent / Path(path).expanduser()
                for lang, path in lists.items()
            }
        languages = DEFAULTS if args.deck == "all" else [args.deck]
        sources = {
            lang: getattr(args, f"compare_{lang}") or lists.get(lang)
            for lang in languages
        }
        check_input_paths(sources.values(), args.output)
    except (OSError, ValueError) as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 1
    failed = False
    for lang in languages:
        print(f"\n{NAMES[lang]} ({decks[lang]})", flush=True)
        try:
            source = sources[lang]
            result = process(decks[lang], lang, args.output, args.dry_run, source)
            print(
                f"  {result['notes']} notes, {result['words']} unique vocabulary items"
            )
            if args.dry_run:
                print(
                    f"  Duplicate notes after changes: {result['duplicates']} "
                    f"({result['tagged']} to tag, {result['untagged']} to untag)"
                )
                if lang == "zh":
                    print(
                        f"  Pinyin after changes: {result['pinyin_ready']}/{result['notes']} notes "
                        f"({result['pinyin']} to update)"
                    )
            else:
                print(
                    f"  Duplicate notes: {result['duplicates']} "
                    f"({result['tagged']} tagged, {result['untagged']} untagged this run)"
                )
                if lang == "zh":
                    print(
                        f"  Pinyin: {result['pinyin_ready']}/{result['notes']} notes "
                        f"({result['pinyin']} updated this run)"
                    )
            if result["missing"] is not None:
                print(f"  {result['missing']} missing words")
            for problem in result["problems"]:
                print(f"  Review: {problem}")
        except (AnkiError, OSError, ValueError) as exc:
            print(f"  Error: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


def parser():
    p = argparse.ArgumentParser(
        description="Maintain independent Anki vocabulary decks."
    )
    p.add_argument("--deck", choices=["all", *DEFAULTS], default="all")
    p.add_argument(
        "--dry-run", action="store_true", help="Preview changes without writing"
    )
    p.add_argument(
        "--output", default="vocabulary", help="Output directory (default: vocabulary)"
    )
    p.add_argument(
        "--config", help="JSON object mapping en, id, zh to exact deck names"
    )
    p.add_argument(
        "--compare", action="store_true", help="Compare all configured word lists"
    )
    p.add_argument(
        "--word-lists",
        default="word-lists.json",
        metavar="FILE",
        help="Word-list configuration (default: word-lists.json)",
    )
    for lang in DEFAULTS:
        p.add_argument(
            f"--compare-{lang}",
            metavar="FILE",
            help=f"Compare a word list with {NAMES[lang]}",
        )
    return p


def main():
    p = parser()
    args = p.parse_args()
    if len(sys.argv) == 1:
        print(
            "Anki Insights\n1. Run all decks\n2. Preview all decks\n3. Compare word lists and run all decks\n4. Quit"
        )
        choice = input("Choose [1-4]: ").strip()
        if choice == "4":
            return
        if choice not in {"1", "2", "3"}:
            p.error("Choose 1, 2, 3 or 4")
        args.dry_run = choice == "2"
        args.compare = choice == "3"
    raise SystemExit(run(args))
