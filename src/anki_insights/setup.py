"""Create a local workflow without changing Anki or replacing user files."""

import json
import shlex
from pathlib import Path

from . import anki
from .config import LOCAL_CONFIG, parse_workflow, validate_code
from .languages import PROFILES


def init_workflow(config):
    if config is not None and not str(config).strip():
        raise ValueError("--config needs a workflow path")
    path = Path(config).expanduser() if config else LOCAL_CONFIG
    if path.exists():
        raise ValueError(
            f"{path} already exists. Edit it or choose another --config path."
        )
    names = sorted(anki.call("deckNames"))
    if not names:
        raise ValueError("Create a deck in Anki first.")
    for i, name in enumerate(names, 1):
        print(f"{i}. {name}")
    print("Choose decks in the order you want them processed.")
    print("Available profiles:", ", ".join(PROFILES))
    decks = {}
    while True:
        selection = input("Deck number (Enter to finish): ").strip()
        if not selection:
            break
        if not selection.isdecimal() or not 1 <= int(selection) <= len(names):
            print("Choose one of the listed numbers.")
            continue
        name = names[int(selection) - 1]
        if any(deck["name"] == name for deck in decks.values()):
            print("That deck is already selected.")
            continue
        code = input(f"Unique short code for {name}: ").strip()
        try:
            validate_code(code)
        except ValueError as exc:
            print(exc)
            continue
        if code in decks:
            print("That code is already selected.")
            continue
        default = code if code in PROFILES else "plain"
        language = input(f"Profile [{default}]: ").strip() or default
        if language not in PROFILES:
            print("Unknown profile. Choose one of the listed profiles.")
            continue
        decks[code] = {"name": name, "profile": language}
    if not decks:
        print("No decks selected. No file created.")
        return
    data = {"decks": decks, "flip_pairs": []}
    parse_workflow(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
    preview = ["anki-insights"]
    if config:
        preview.extend(["--config", str(path)])
    print(f"Created {path}. Automatic flipping is off.")
    print(shlex.join([*preview, "--dry-run"]))
