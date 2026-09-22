"""Use competing processes to exercise the same locks as real CLI invocations."""

import subprocess
import sys
from contextlib import contextmanager

import pytest
from anki_warehouse.cli import app
from anki_warehouse.locking import path_lock
from typer.testing import CliRunner


@contextmanager
def competing_lock(path):
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys; from pathlib import Path; "
            "from anki_warehouse.locking import path_lock; "
            "lock = path_lock(Path(sys.argv[1])); lock.__enter__(); "
            "print('locked', flush=True); sys.stdin.read(); lock.__exit__(None, None, None)",
            str(path),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout.readline() == "locked\n"
        yield
    finally:
        process.communicate("", timeout=10)
        assert process.returncode == 0


@pytest.mark.parametrize(
    ("command", "path"),
    [(command, "data/warehouse/anki.duckdb") for command in ("sync", "check", "load")]
    + [(command, "warehouse/dbt") for command in ("sync", "check")]
    + [(command, "data/gold") for command in ("sync", "check")]
    + [(command, "data/bronze/anki") for command in ("sync", "load")],
)
def test_shared_resources_block_commands_before_any_anki_access(
    tmp_path, monkeypatch, command, path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "anki_warehouse.cli.AnkiClient",
        lambda *args: pytest.fail("A competing command must fail before Anki access"),
    )
    with competing_lock(tmp_path / path):
        result = CliRunner().invoke(app, [command])
    assert isinstance(result.exception, ValueError)
    assert "Another warehouse command is using" in str(result.exception)


def test_nested_lock_is_reentrant_and_released_after_failure(tmp_path):
    path = tmp_path / "database"
    with pytest.raises(RuntimeError, match="interrupted"):
        with path_lock(path), path_lock(path):
            raise RuntimeError("interrupted")
    # A different process can now acquire it, and this process must respect that.
    with competing_lock(path), pytest.raises(ValueError, match="Another warehouse"):
        with path_lock(path):
            pytest.fail("Lock was not released or competition was ignored")
    with path_lock(path):
        pass
