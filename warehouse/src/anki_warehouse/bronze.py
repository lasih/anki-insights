"""Bronze ingestion: retain source values; normalization belongs to silver."""

from __future__ import annotations

import csv
from dataclasses import astuple, dataclass
from pathlib import Path

from anki_insights.anki import AnkiClient, deck_query

FIELDS = {
    "mandarin": ("front", "pinyin", "back", "english"),
    "english": ("front", "back", "hanzi"),
    "indonesian": ("front", "back", "hanzi"),
}
DECKS = {"mandarin": "🇨🇳", "english": "🇦🇺", "indonesian": "🇮🇩"}
EXPORT_DIR = Path("data/bronze/anki")
DATABASE = Path("data/warehouse/anki.duckdb")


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
    note_id: int | None = None  # Anki writeback handle only; never a phrase key.


def default_exports() -> list[DeckExport]:
    return [
        DeckExport(lang, EXPORT_DIR / f"{lang}.txt", deck)
        for lang, deck in DECKS.items()
    ]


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
        for name in ("notetype", "deck", "tags"):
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
        if seen_ids.intersection(ids):
            raise ValueError(
                "A note belongs to multiple language decks; separate those notes first"
            )
        seen_ids.update(ids)
        for note in client.get_notes(ids):
            fields = {
                name.casefold(): field["value"]
                for name, field in note["fields"].items()
            }
            if any(name not in fields for name in FIELDS[language]):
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
                    fields["front"],
                    fields["back"],
                    fields["front"] if language == "mandarin" else fields["hanzi"],
                    fields.get("pinyin"),
                    fields.get("english"),
                    " ".join(tags),
                    f"anki://{language}",
                    note["noteId"],
                    True,
                    note["noteId"],
                )
            )
    return notes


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
                    source_line bigint, is_html boolean, note_id bigint,
                    loaded_at timestamp default current_timestamp
                )
            """)
            if notes:
                connection.executemany(
                    "insert into bronze.anki_notes values ("
                    + ", ".join(["?"] * 13)
                    + ", default)",
                    [astuple(note) for note in notes],
                )
            connection.execute("commit")
    except duckdb.Error as exc:
        raise ValueError(f"Unable to load warehouse {database}: {exc}") from exc
    return {
        language: sum(note.language == language for note in notes)
        for language in FIELDS
    }


def load_warehouse(exports: list[DeckExport], database: Path) -> dict[str, int]:
    if len(exports) != 3 or {item.language for item in exports} != set(FIELDS):
        raise ValueError("Provide exactly one Mandarin, English and Indonesian export")
    paths = {item.path.resolve() for item in exports}
    if len(paths) != 3 or database.resolve() in paths:
        raise ValueError("Export paths and database path must all be different")
    return replace_bronze(
        [note for export in exports for note in read_export(export)], database
    )
