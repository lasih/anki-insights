import pytest
from anki_warehouse import load_warehouse, read_export
from anki_warehouse.cli import app
from typer.testing import CliRunner

from .conftest import write_export

duckdb = pytest.importorskip("duckdb")


def test_bronze_preserves_raw_fields_tags_and_multiline_provenance(tmp_path):
    path = tmp_path / "mandarin.txt"
    spec = write_export(
        path,
        "mandarin",
        [
            (
                [
                    "<b>你好</b>",
                    "ni3 hao3",
                    " Halo\n teman\t! ",
                    'Cafe\u0301 &amp; "tea"',
                ],
                "🦈 💎",
            ),
            (["再见", "zai4 jian4", "Sampai jumpa", "Bye"], "💎"),
        ],
    )
    first, second = read_export(spec)
    assert first.hanzi == "<b>你好</b>"
    assert first.back == " Halo\n teman\t! "
    assert first.english == 'Cafe\u0301 &amp; "tea"'
    assert first.tags == "🦈 💎"
    assert (first.source_line, second.source_line) == (6, 8)
    assert first.note_id is None


@pytest.mark.parametrize(
    "problem",
    ["short", "empty", "wrong_deck", "bad_header", "bad_quote", "missing_tags"],
)
def test_bad_exports_preserve_previous_snapshot(exports, tmp_path, problem):
    database = tmp_path / "notes.duckdb"
    load_warehouse(exports, database)
    path = exports[-1].path
    original = path.read_text(encoding="utf-8-sig")
    headers = "\n".join(original.splitlines()[:5]) + "\n"
    changes = {
        "short": original + "too\tfew\tcolumns\n",
        "empty": headers,
        "wrong_deck": original.replace("🇮🇩", "🇦🇺"),
        "bad_header": original.replace("#deck column:2", "#deck column:1"),
        "bad_quote": headers + '"unterminated\n',
        "missing_tags": original.replace("#tags column:6\n", ""),
    }
    path.write_text(changes[problem])
    with pytest.raises(ValueError):
        load_warehouse(exports, database)
    with duckdb.connect(str(database)) as connection:
        assert connection.sql("select count(*) from bronze.anki_notes").fetchone() == (
            3,
        )


def test_cli_reimport_replaces_snapshot(exports, tmp_path):
    database = tmp_path / "notes.duckdb"
    args = ["load", "--database", str(database)]
    for spec in exports:
        args.extend([f"--{spec.language}", str(spec.path)])
    for _ in range(2):
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, result.output
    with duckdb.connect(str(database)) as connection:
        assert connection.sql("select count(*) from bronze.anki_notes").fetchone() == (
            3,
        )


def test_column_batches_preserve_values_nulls_order_and_empty_snapshots(
    exports, tmp_path
):
    from dataclasses import astuple, replace

    from anki_warehouse.bronze import replace_bronze

    source = [note for export in exports for note in read_export(export)]
    notes = [
        replace(source[index % 3], source_line=index, sequence=f"{index:06d}")
        for index in range(2501)
    ]
    database = tmp_path / "notes.duckdb"
    counts = replace_bronze(notes, database)
    assert sum(counts.values()) == len(notes)
    with duckdb.connect(str(database)) as connection:
        assert connection.sql(
            "select * exclude (loaded_at) from bronze.anki_notes order by source_line"
        ).fetchall() == [astuple(note) for note in notes]
        assert connection.sql(
            "select count(distinct loaded_at) from bronze.anki_notes"
        ).fetchone() == (1,)
    assert not any(replace_bronze([], database).values())
    with duckdb.connect(str(database)) as connection:
        assert connection.sql("select count(*) from bronze.anki_notes").fetchone() == (
            0,
        )


def test_failed_later_insert_batch_rolls_back_entire_bronze_replacement(
    exports, tmp_path
):
    from dataclasses import replace

    from anki_warehouse.bronze import replace_bronze

    database = tmp_path / "notes.duckdb"
    load_warehouse(exports, database)
    with duckdb.connect(str(database)) as connection:
        original = connection.sql("select * from bronze.anki_notes").fetchall()
    note = read_export(exports[0])[0]
    notes = [replace(note, source_line=index) for index in range(1000)]
    notes.append(replace(note, source_line="invalid integer"))
    with pytest.raises(ValueError, match="Unable to load warehouse"):
        replace_bronze(notes, database)
    with duckdb.connect(str(database)) as connection:
        assert connection.sql("select * from bronze.anki_notes").fetchall() == original


def test_streamed_snapshot_is_lossless_and_failed_iteration_preserves_previous_file(
    exports, tmp_path
):
    import json
    from dataclasses import asdict

    from anki_warehouse.bronze import write_snapshot

    notes = [note for export in exports for note in read_export(export)]
    destination = tmp_path / "snapshot.json"
    write_snapshot(iter(notes), destination)
    assert json.loads(destination.read_text()) == [asdict(note) for note in notes]
    original = destination.read_bytes()

    def interrupted():
        yield notes[0]
        raise ValueError("source interrupted")

    with pytest.raises(ValueError, match="source interrupted"):
        write_snapshot(interrupted(), destination)
    assert destination.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))
    write_snapshot(iter([]), destination)
    assert json.loads(destination.read_text()) == []


@pytest.mark.parametrize(
    "relative_path", ["bronze", "bronze/live.json", "bronze/live.json/anki.duckdb"]
)
def test_snapshot_database_path_overlap_is_rejected_before_loading(
    tmp_path, relative_path
):
    from anki_warehouse.bronze import save_live_bronze

    database = tmp_path / relative_path
    database.parent.mkdir(parents=True, exist_ok=True)
    database.write_bytes(b"existing database")
    with pytest.raises(ValueError, match="must not contain each other"):
        save_live_bronze([], database, tmp_path / "bronze")
    assert database.read_bytes() == b"existing database"
