"""Bronze ingestion: retain source values; normalization belongs to silver."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from dataclasses import asdict, astuple, dataclass
from pathlib import Path

from anki_insights.anki import AnkiClient, deck_query
from anki_insights.iterables import batches
from anki_insights.storage import atomic_text

from .locking import locked

MODELS = {"mandarin": "中文", "indonesian": "Lang", "english": "Lang"}

FIELDS = {
    "mandarin": ("front", "pinyin", "back", "english"),
    "english": ("front", "back", "hanzi"),
    "indonesian": ("front", "back", "hanzi"),
}
FLAGS = {"mandarin": "🇨🇳", "english": "🇦🇺", "indonesian": "🇮🇩"}
DECKS = {language: f"🇨🇳::{flag}" for language, flag in FLAGS.items()}
EXPORT_DIR = Path("data/bronze/anki")
DATABASE = Path("data/warehouse/anki.duckdb")


def discover_decks(
    client: AnkiClient, overrides: dict[str, str | None] | None = None
) -> dict[str, str]:
    """Prefer language subdecks under a Chinese parent; accept legacy roots."""
    names = client.deck_names()
    overrides = overrides or {}
    # Match flags on the deck's own name: a Chinese ancestor does not make its
    # Australian and Indonesian descendants Mandarin decks.
    mandarin_names = [
        name for name in names if FLAGS["mandarin"] in name.rsplit("::", 1)[-1]
    ]
    parents = [
        name
        for name in mandarin_names
        if any(child.rpartition("::")[0] == name for child in mandarin_names)
    ]
    explicit_mandarin = overrides.get("mandarin")
    if explicit_mandarin:
        parents = [
            parent for parent in parents if explicit_mandarin.startswith(parent + "::")
        ]
    if len(parents) > 1 and not all(overrides.get(language) for language in FLAGS):
        raise ValueError(
            f"Expected one 🇨🇳 parent deck, found {parents}; pass --mandarin-deck"
        )
    parent = parents[0] if len(parents) == 1 else None
    result = {}
    for language, flag in FLAGS.items():
        explicit = overrides.get(language)
        candidates = [
            name
            for name in names
            if flag in name.rsplit("::", 1)[-1]
            and (parent is None or name.startswith(parent + "::"))
        ]
        roots = [
            name
            for name in candidates
            if not any(name.startswith(parent + "::") for parent in candidates)
        ]
        if explicit:
            if explicit not in names:
                raise ValueError(f"Deck {explicit!r} does not exist")
            result[language] = explicit
        elif len(roots) == 1:
            result[language] = roots[0]
        else:
            raise ValueError(
                f"Expected one {flag} deck root, found {roots}; pass --{language}-deck"
            )
    values = list(result.values())
    if any(
        left == right or left.startswith(right + "::") or right.startswith(left + "::")
        for index, left in enumerate(values)
        for right in values[index + 1 :]
    ):
        raise ValueError("Language deck roots must not overlap")
    return result


def write_snapshot(notes: Iterable[ExportNote], path: Path) -> None:
    """Atomic, lossless local snapshot, including live note IDs and tag strings."""
    with atomic_text(path) as handle:
        handle.write("[")
        for index, note in enumerate(notes):
            handle.write(",\n" if index else "\n")
            json.dump(asdict(note), handle, ensure_ascii=False, indent=2)
        handle.write("\n]\n")


@locked("database", "output")
def save_live_bronze(
    notes: list[ExportNote], database: Path, output: Path = EXPORT_DIR
) -> dict[str, int]:
    snapshot = output / "live.json"
    snapshot_path, database_path = snapshot.resolve(), database.resolve()
    if snapshot_path.is_relative_to(database_path) or database_path.is_relative_to(
        snapshot_path
    ):
        raise ValueError(
            "Snapshot and database paths must be different and must not contain each other"
        )
    counts = replace_bronze(notes, database)
    write_snapshot(notes, snapshot)
    return counts


@dataclass(frozen=True)
class DeckExport:
    language: str
    path: Path
    deck_name: str


@dataclass(frozen=True)
class ExportNote:
    language: str
    note_type: str
    deck_name: str
    front: str
    back: str
    hanzi: str
    pinyin: str | None
    english: str | None
    tags: str
    source_file: str
    source_line: int
    is_html: bool
    note_id: int | None = None  # Writeback handle and creation order; not a phrase key.
    sequence: str = ""  # Regenerated display/order number; never a matching key.


def read_export(export: DeckExport) -> list[ExportNote]:
    """Read the explicit note-type/deck/fields/tags TSV contract."""
    if export.language not in FIELDS or not export.deck_name.strip():
        raise ValueError("Provide a supported language and nonblank deck name")
    notes = []
    with export.path.open(encoding="utf-8-sig", newline="") as handle:
        headers: dict[str, str] = {}
        header_lines = 0
        while True:
            position = handle.tell()
            line = handle.readline()
            if not line.startswith("#") or "\t" in line:
                handle.seek(position)
                break
            key, separator, value = line[1:].rstrip("\r\n").partition(":")
            if not separator or key in headers:
                raise ValueError(f"{export.path}: invalid or duplicate header {key!r}")
            headers[key] = value
            header_lines += 1
        if headers.get("separator") != "tab" or headers.get("html") not in {
            "true",
            "false",
        }:
            raise ValueError(
                f"{export.path}: expected #separator:tab and #html:true/false"
            )
        metadata = {}
        metadata_names = ["notetype", "deck", "tags"]
        if "sequence column" in headers:
            metadata_names.append("sequence")
        for name in metadata_names:
            try:
                metadata[name] = int(headers[f"{name} column"]) - 1
            except (KeyError, ValueError) as exc:
                raise ValueError(
                    f"{export.path}: missing or invalid #{name} column"
                ) from exc
        field_names = FIELDS[export.language]
        width = len(metadata) + len(field_names)
        if (
            len(set(metadata.values())) != len(metadata)
            or any(index < 0 or index >= width for index in metadata.values())
            or any(
                key.endswith(" column") and key[:-7] not in metadata for key in headers
            )
        ):
            raise ValueError(
                f"{export.path}: unsupported or overlapping metadata columns"
            )
        reader = csv.reader(handle, delimiter="\t", strict=True)
        try:
            while True:
                source_line = header_lines + reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                if not row:
                    continue
                if len(row) != width:
                    raise ValueError(
                        f"{export.path}:{source_line}: expected {width} columns, got {len(row)}"
                    )
                deck = row[metadata["deck"]]
                if deck != export.deck_name and not deck.startswith(
                    export.deck_name + "::"
                ):
                    raise ValueError(
                        f"{export.path}:{source_line}: unexpected deck {deck!r}"
                    )
                fields = dict(
                    zip(
                        field_names,
                        (
                            value
                            for index, value in enumerate(row)
                            if index not in metadata.values()
                        ),
                        strict=True,
                    )
                )
                notes.append(
                    ExportNote(
                        export.language,
                        row[metadata["notetype"]],
                        deck,
                        fields["front"],
                        fields["back"],
                        fields["front"]
                        if export.language == "mandarin"
                        else fields["hanzi"],
                        fields.get("pinyin"),
                        fields.get("english"),
                        row[metadata["tags"]],
                        str(export.path.resolve()),
                        source_line,
                        headers["html"] == "true",
                        sequence=row[metadata["sequence"]]
                        if "sequence" in metadata
                        else "",
                    )
                )
        except csv.Error as exc:
            raise ValueError(
                f"{export.path}:{header_lines + reader.line_num}: invalid TSV: {exc}"
            ) from exc
    if not notes:
        raise ValueError(f"{export.path}: export contains no notes")
    return notes


def fetch_live_notes(client: AnkiClient, decks: dict[str, str]) -> list[ExportNote]:
    """Take a fresh snapshot of each deck; resolve field names case-insensitively."""
    if set(decks) != set(FIELDS) or any(not deck.strip() for deck in decks.values()):
        raise ValueError("Provide all three languages and nonblank deck names")
    notes = []
    seen_ids: set[int] = set()
    for language, deck in decks.items():
        ids = client.find_notes(deck_query(deck))
        if len(set(ids)) != len(ids):
            raise ValueError(
                f"Anki returned duplicate note IDs for {deck!r}; reload from Anki"
            )
        if seen_ids.intersection(ids):
            raise ValueError(
                "A note belongs to multiple language decks; separate those notes first"
            )
        seen_ids.update(ids)
        for note in client.iter_notes(ids):
            raw_fields = note.get("fields")
            if not isinstance(raw_fields, dict) or any(
                not isinstance(name, str)
                or not isinstance(field, dict)
                or not isinstance(field.get("value"), str)
                for name, field in raw_fields.items()
            ):
                raise ValueError(
                    f"Note {note['noteId']}: invalid fields from AnkiConnect"
                )
            fields = {
                name.casefold(): field["value"] for name, field in raw_fields.items()
            }
            if len(fields) != len(note["fields"]):
                raise ValueError(
                    f"Note {note['noteId']}: ambiguous field capitalization"
                )
            if note.get("modelName") == MODELS[language] and any(
                name not in fields for name in FIELDS[language]
            ):
                raise ValueError(
                    f"Note {note['noteId']} in {deck}: expected fields {FIELDS[language]}"
                )
            tags = note.get("tags")
            model = note.get("modelName")
            if (
                not isinstance(tags, list)
                or not all(isinstance(tag, str) for tag in tags)
                or not isinstance(model, str)
            ):
                raise ValueError(
                    f"Note {note['noteId']}: incomplete tags or note type from AnkiConnect"
                )
            notes.append(
                ExportNote(
                    language,
                    model,
                    deck,
                    fields.get("front", ""),
                    fields.get("back", ""),
                    fields.get("front" if model == "中文" else "hanzi", ""),
                    fields.get("pinyin"),
                    fields.get("english"),
                    " ".join(tags),
                    f"anki://{language}",
                    note["noteId"],
                    True,
                    note["noteId"],
                    fields.get("sequence", ""),
                )
            )
    return notes


@locked("database")
def replace_bronze(notes: list[ExportNote], database: Path) -> dict[str, int]:
    try:
        import duckdb
    except ImportError as exc:
        raise ValueError(
            "Install warehouse dependencies: pip install -e . -e ./warehouse"
        ) from exc
    database.parent.mkdir(parents=True, exist_ok=True)
    try:
        with duckdb.connect(str(database)) as connection:
            connection.execute("begin transaction")
            connection.execute("create schema if not exists bronze")
            connection.execute("""
                create or replace table bronze.anki_notes (
                    language varchar, note_type varchar, deck_name varchar,
                    front varchar, back varchar, hanzi varchar, pinyin varchar,
                    english varchar, tags varchar, source_file varchar,
                    source_line bigint, is_html boolean, note_id bigint, sequence varchar,
                    loaded_at timestamp default current_timestamp
                )
            """)
            # Bind bounded column arrays, avoiding one SQL execution per note.
            # Explicit casts also support columns containing only NULL values.
            types = [
                column[1]
                for column in connection.execute(
                    "describe bronze.anki_notes"
                ).fetchall()
            ][:-1]  # loaded_at is generated by DuckDB.
            insert = (
                "insert into bronze.anki_notes select "
                + ", ".join(f"unnest(?::{kind}[])" for kind in types)
                + ", current_timestamp"
            )
            for batch in batches(notes, 1000):
                columns = [
                    list(column)
                    for column in zip(*(astuple(note) for note in batch), strict=True)
                ]
                connection.execute(insert, columns)
            connection.execute("commit")
    except duckdb.Error as exc:
        raise ValueError(f"Unable to load warehouse {database}: {exc}") from exc
    return {
        language: sum(note.language == language for note in notes)
        for language in FIELDS
    }


@locked("database")
def load_warehouse(exports: list[DeckExport], database: Path) -> dict[str, int]:
    if len(exports) != 3 or {item.language for item in exports} != set(FIELDS):
        raise ValueError("Provide exactly one Mandarin, English and Indonesian export")
    paths = {item.path.resolve() for item in exports}
    if len(paths) != 3 or database.resolve() in paths:
        raise ValueError("Export paths and database path must all be different")
    return replace_bronze(
        [note for export in exports for note in read_export(export)], database
    )
