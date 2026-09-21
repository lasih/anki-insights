import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from anki_warehouse.bronze import DECKS, DeckExport

PROJECT = Path(__file__).resolve().parents[2] / "warehouse" / "dbt"


def write_export(path, language, rows, *, is_html=True):
    width = 7 if language == "mandarin" else 6
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        handle.write(
            f"#separator:tab\n#html:{str(is_html).lower()}\n"
            f"#notetype column:1\n#deck column:2\n#tags column:{width}\n"
        )
        writer = csv.writer(handle, delimiter="\t")
        for fields, tags in rows:
            writer.writerow(
                [
                    "中文" if language == "mandarin" else "Lang",
                    DECKS[language],
                    *fields,
                    tags,
                ]
            )
    return DeckExport(language, path, DECKS[language])


def triple(key="你好", english="Hello", indonesian="Halo", tags="💎 🦈"):
    return {
        "mandarin": ([key, "ni3 hao3", indonesian, english], tags),
        "english": ([english, indonesian, key], tags),
        "indonesian": ([indonesian, english, key], tags),
    }


@pytest.fixture
def exports(tmp_path):
    return [
        write_export(tmp_path / f"{lang}.txt", lang, [row])
        for lang, row in triple().items()
    ]


@pytest.fixture
def project(tmp_path):
    pytest.importorskip("dbt.cli.main")
    return Path(
        shutil.copytree(
            PROJECT,
            tmp_path / "dbt",
            ignore=shutil.ignore_patterns("target", "logs", "__pycache__"),
        )
    )


def dbt(project, database, command, *args):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "dbt.cli.main",
            command,
            "--project-dir",
            str(project),
            "--profiles-dir",
            str(project),
            *args,
        ],
        env={
            **os.environ,
            "ANKI_DUCKDB_PATH": str(database),
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
            "DBT_USE_COLORS": "false",
        },
        capture_output=True,
        text=True,
        timeout=120,
    )
