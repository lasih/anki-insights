import pytest
from typer.testing import CliRunner

from anki_insights.cli import app
from anki_insights.warehouse import load_warehouse, read_export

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
    args = ["warehouse-load", "--database", str(database)]
    for spec in exports:
        args.extend([f"--{spec.language}", str(spec.path)])
    for _ in range(2):
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 0, result.output
    with duckdb.connect(str(database)) as connection:
        assert connection.sql("select count(*) from bronze.anki_notes").fetchone() == (
            3,
        )
