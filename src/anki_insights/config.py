"""Read one independent workflow. No deck names or pairings are built in."""

import json
import re
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

from .frequency.quality import VARIANTS, Preferences
from .languages import PROFILES, profile
from .priority import DEFAULT_PRIORITY_TAGS, PriorityTags

LOCAL_CONFIG = Path("workflow.json")
SETTINGS = {
    "decks",
    "aliases",
    "flip_pairs",
    "steps",
    "word_lists",
    "frequency_selection",
    "priority_tags",
}
UPDATE_DUPLICATE_TAGS = "update_duplicate_tags"
REGENERATE_NOTE_FIELDS = "regenerate_note_fields"
EXPORT_VOCABULARY = "export_vocabulary"
MINIMIZE = "minimize_frequent_word_deck"
DEFAULT_STEPS = (UPDATE_DUPLICATE_TAGS, REGENERATE_NOTE_FIELDS, EXPORT_VOCABULARY)
STEPS = frozenset(DEFAULT_STEPS)
AVAILABLE_STEPS = (*DEFAULT_STEPS, MINIMIZE)
LEGACY_STEPS = {
    "duplicates": UPDATE_DUPLICATE_TAGS,
    "fields": REGENERATE_NOTE_FIELDS,
    "export": EXPORT_VOCABULARY,
}


class ConfigError(ValueError):
    """The selected workflow or word list needs attention."""


def read_mapping(path):
    def unique_keys(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ConfigError(f"Duplicate key {key!r} in {path}")
            result[key] = value
        return result

    try:
        data = json.loads(
            path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys
        )
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Invalid JSON in {path} at line {exc.lineno}, column {exc.colno}. {exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Expected a JSON object in {path}")
    return data


def validate_code(code):
    if code == "all" or not re.fullmatch(r"[a-z][a-z0-9_]*", code):
        raise ConfigError(
            f"Invalid deck code {code!r}. Use lowercase letters, digits and underscores, starting with a letter. 'all' is reserved."
        )


@dataclass(frozen=True)
class Deck:
    code: str
    name: str
    language: str
    priority_tags: PriorityTags = DEFAULT_PRIORITY_TAGS

    @property
    def rules(self):
        return profile(self.language)

    @property
    def label(self):
        return self.rules.name or self.code


def parse_priority_tags(data, defaults=DEFAULT_PRIORITY_TAGS):
    if not isinstance(data, dict) or data.keys() - {"protected", "foundation", "advanced"}:
        raise ConfigError("priority_tags accepts protected, foundation and advanced")
    if any(type(value) is not bool for value in data.values()):
        raise ConfigError("priority_tags values must be true or false")
    return replace(defaults, **data)


def parse_deck(code, entry, priority_tags=DEFAULT_PRIORITY_TAGS):
    validate_code(code)
    language = code
    if isinstance(entry, dict):
        if entry.keys() - {"name", "profile", "priority_tags"}:
            raise ConfigError(
                f"Only name, profile and priority_tags are supported for deck {code}"
            )
        if "priority_tags" in entry:
            priority_tags = parse_priority_tags(entry["priority_tags"], priority_tags)
        if "profile" in entry:
            language = entry["profile"]
            if not isinstance(language, str) or language not in PROFILES:
                raise ConfigError(f"Unknown profile {language!r} for {code}")
        entry = entry.get("name")
    if not isinstance(entry, str) or not entry.strip():
        raise ConfigError(f"Missing deck name for {code}")
    return Deck(code, entry, language, priority_tags)


@dataclass(frozen=True)
class Workflow:
    decks: dict[str, Deck]
    flip_pairs: tuple[tuple[str, str], ...]
    aliases: dict[str, str]
    steps: frozenset[str]
    inputs: tuple[Path, ...]
    word_lists: Path | None = None
    frequency_selection: Preferences = field(default_factory=Preferences)

    @classmethod
    def empty(cls):
        return cls({}, (), {}, frozenset(), ())

    def description(self):
        pairs = ", ".join(
            f"{self.decks[a].label} ↔ {self.decks[b].label}" for a, b in self.flip_pairs
        )
        flips = (
            f"Automatic reverse notes for all-deck runs: {pairs}."
            if pairs
            else "Automatic flipping is off."
        )
        if not self.decks:
            return flips
        actions = []
        if MINIMIZE in self.steps:
            actions.append("minimize frequent-word deck and tag overflow notes")
        if UPDATE_DUPLICATE_TAGS in self.steps:
            actions.append("update duplicate tags")
        if REGENERATE_NOTE_FIELDS in self.steps:
            for deck in self.decks.values():
                field = deck.rules.generated_field
                if field:
                    actions.append(f"regenerate {deck.label} {field.name} from Front")
        if EXPORT_VOCABULARY in self.steps:
            actions.append("export vocabulary")
        if not actions:
            return flips + "\nMaintenance: off."
        return flips + "\nMaintenance\n  - " + "\n  - ".join(dict.fromkeys(actions))


def parse_pairs(pairs, decks):
    if not isinstance(pairs, list):
        raise ConfigError("flip_pairs must be an array of deck pairs")
    paired = set()
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ConfigError("Each flip pair needs two deck codes")
        for code in pair:
            if not isinstance(code, str) or code not in decks:
                raise ConfigError(f"Unknown deck in flip_pairs: {code!r}")
            if code in paired:
                raise ConfigError(f"Each deck can have only one flip partner: {code}")
            paired.add(code)
    return tuple(map(tuple, pairs))


def canonical_step_names(steps):
    return [LEGACY_STEPS.get(step, step) for step in steps]


def parse_steps(steps):
    if not isinstance(steps, list) or not all(isinstance(s, str) for s in steps):
        raise ConfigError("steps must be an array of maintenance step names")
    names = canonical_step_names(steps)
    for name in names:
        if name not in AVAILABLE_STEPS:
            raise ConfigError(
                f"Unknown step {name!r}. Choose from {', '.join(AVAILABLE_STEPS)}"
            )
    if len(names) != len(set(names)):
        raise ConfigError("Duplicate maintenance step")
    if MINIMIZE in names and UPDATE_DUPLICATE_TAGS in names:
        raise ConfigError(f"Choose either {MINIMIZE} or {UPDATE_DUPLICATE_TAGS}")
    return names


def parse_frequency_selection(data):
    keys = {item.name for item in fields(Preferences)}
    if not isinstance(data, dict) or data.keys() - keys:
        raise ConfigError(f"frequency_selection accepts {', '.join(sorted(keys))}")
    prefs = Preferences(**data)
    if type(prefs.minimum_coverage) is not int or prefs.minimum_coverage < 1:
        raise ConfigError("minimum_coverage must be a positive integer")
    for key in ("prefer_short_sentences", "prefer_reviewed_cards"):
        if type(getattr(prefs, key)) is not bool:
            raise ConfigError(f"{key} must be a boolean")
    variants = prefs.language_variants
    if not isinstance(variants, dict) or any(
        not isinstance(locale, str)
        or locale not in VARIANTS
        or locale.split("-")[0] != language
        for language, locale in variants.items()
    ):
        raise ConfigError('Use language_variants such as {"en":"en-AU","es":"es-MX"}')
    return prefs


def parse_workflow(data, inputs=()):
    unknown = data.keys() - SETTINGS
    if unknown:
        raise ConfigError(f"Unknown workflow settings: {', '.join(sorted(unknown))}")
    entries = data.get("decks")
    if not isinstance(entries, dict) or not entries:
        raise ConfigError("Provide at least one entry in decks")
    priority_tags = parse_priority_tags(data.get("priority_tags", {}))
    decks = {
        code: parse_deck(code, entry, priority_tags) for code, entry in entries.items()
    }
    aliases = data.get("aliases", {})
    if not isinstance(aliases, dict) or aliases.keys() & decks.keys():
        raise ConfigError("Aliases must be a separate mapping with unique names")
    if not all(
        key.strip() and isinstance(name, str) and name.strip()
        for key, name in aliases.items()
    ):
        raise ConfigError("Aliases and deck names must be nonempty strings")
    names = [deck.name for deck in decks.values()] + list(aliases.values())
    if len(set(names)) != len(names):
        raise ConfigError("Each code must use a different deck")
    pairs = parse_pairs(data.get("flip_pairs", []), decks)
    steps = parse_steps(data["steps"]) if "steps" in data else DEFAULT_STEPS
    word_lists = None
    if "word_lists" in data:
        path = data["word_lists"]
        if not isinstance(path, str) or not path.strip():
            raise ConfigError("word_lists needs a path to a JSON file")
        base = inputs[-1].resolve().parent if inputs else Path.cwd()
        word_lists = base / Path(path).expanduser()
    return Workflow(
        decks,
        pairs,
        aliases,
        frozenset(steps),
        inputs,
        word_lists,
        parse_frequency_selection(data.get("frequency_selection", {})),
    )


def is_deck_map(data):
    """Recognize legacy files mapping deck codes directly to names."""
    return (
        bool(data)
        and not data.keys() & SETTINGS
        and all(isinstance(value, str) for value in data.values())
    )


def load_workflow(config=None):
    if config is not None and not str(config).strip():
        raise ConfigError("--config needs a workflow path")
    if config is None and not LOCAL_CONFIG.exists():
        return Workflow.empty()
    path = Path(config).expanduser() if config else LOCAL_CONFIG
    data = read_mapping(path)
    inputs = (path,)
    # Legacy flat --config files rename local decks and add flip-only aliases.
    # A structured workflow always stands alone.
    if config and is_deck_map(data):
        if LOCAL_CONFIG.exists() and not path.samefile(LOCAL_CONFIG):
            overrides = data
            data = read_mapping(LOCAL_CONFIG)
            local = parse_workflow(data)
            inputs += (LOCAL_CONFIG,)
            for code, name in overrides.items():
                if code in local.decks:
                    old = data["decks"][code]
                    data["decks"][code] = (
                        {**old, "name": name} if isinstance(old, dict) else name
                    )
                else:
                    data.setdefault("aliases", {})[code] = name
        else:
            data = {"decks": data}
    return parse_workflow(data, inputs)


def word_list_paths(file):
    """Read declared list locations without requiring the decks or files to exist."""
    path = Path(file).expanduser().resolve()
    entries = read_mapping(path)
    return {
        code: path.parent / Path(entry).expanduser()
        for code, entry in entries.items()
        if isinstance(entry, str) and entry.strip()
    }


def resolve_lists(workflow, codes, overrides, compare_all, word_lists):
    """Select comparisons and protect configured inputs even on export-only runs."""
    compare_all = compare_all or MINIMIZE in workflow.steps
    if word_lists is not None and (not compare_all or not str(word_lists).strip()):
        raise ConfigError("Use --word-lists FILE with --compare or minimization")
    selected = word_lists or workflow.word_lists
    needed = set(codes) - overrides.keys() if compare_all else set()
    if needed and not selected:
        raise ConfigError("Set word_lists in the workflow or pass --word-lists FILE.")

    sources = dict(overrides)
    inputs = [*workflow.inputs, *overrides.values()]
    for file in dict.fromkeys((workflow.word_lists, selected)):
        if not file:
            continue
        inputs.append(file)
        required = file == selected and bool(needed)
        if not needed and not sources and EXPORT_VOCABULARY not in workflow.steps:
            continue
        try:
            paths = word_list_paths(file)
        except (OSError, ValueError):
            if required:
                raise
            # A missing or unreadable unused list map must not block other steps.
            continue
        inputs.extend(paths.values())
        if not required:
            continue
        missing = needed - paths.keys()
        if missing:
            raise ConfigError(
                f"Missing word-list path for {', '.join(sorted(missing))} in {file}"
            )
        sources.update((code, paths[code]) for code in codes if code in needed)
    return sources, inputs


def check_input_paths(sources, output, exports, comparisons, selections=()):
    """Check only planned writes, including symbolic links and hard links."""
    if not exports and not comparisons and not selections:
        return
    output = Path(output).expanduser().resolve()
    if output.exists() and not output.is_dir():
        raise ConfigError(f"Output must be a directory: {output}")

    def identity(path):
        # Existing paths may be hard links. Missing paths can still alias via a symlink.
        try:
            info = path.stat()
        except FileNotFoundError:
            return path.resolve()
        return info.st_dev, info.st_ino

    inputs = {identity(Path(path).expanduser()) for path in sources if path}
    destinations = set()
    for kind, codes in (
        ("words.txt", exports),
        ("missing.txt", comparisons),
        ("frequency.jsonl", selections),
    ):
        for code in codes:
            path = output / f"{code}_{kind}"
            key = identity(path)
            if key in inputs:
                raise ConfigError(f"An output file would overwrite an input: {path}")
            if key in destinations:
                raise ConfigError(f"Two reports would write to the same file: {path}")
            if path.exists() and not path.is_file():
                raise ConfigError(f"Expected an output file: {path}")
            destinations.add(key)
