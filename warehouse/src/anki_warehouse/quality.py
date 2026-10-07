"""Run dbt's audits and synchronize their exact issue tags back to Anki."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

from anki_insights.anki import AnkiClient, AnkiClientError
from anki_insights.paths import ANKI_URL
from anki_insights.storage import atomic_text

from .bronze import FIELDS, ExportNote, fetch_live_notes, replace_bronze
from .locking import locked
from .normalization import DEDUP_TAG, ISSUE_PREFIX


@dataclass(frozen=True)
class CheckResult:
    total_notes: int
    issue_count: int
    flagged_notes: int
    added_tags: int
    removed_tags: int
    success: bool


def _signature(notes: list[ExportNote]) -> set[ExportNote]:
    # Keep dedup state in the freshness check, even though it is excluded from
    # cross-language tag matching. Pronunciation errors also remain significant:
    # the audit cannot revalidate conversion or clear a newly reported failure.
    return {
        replace(
            note,
            tags=" ".join(
                sorted(
                    {
                        tag
                        for tag in note.tags.split()
                        if not tag.startswith(ISSUE_PREFIX)
                        or tag == ISSUE_PREFIX + "pinyin_error"
                    }
                )
            ),
        )
        for note in notes
    }


def _mirrored_tags(tags: str, enabled: bool) -> str:
    values = set(tags.split()) - {DEDUP_TAG}
    if enabled:
        values.add(DEDUP_TAG)
    return " ".join(sorted(values))


def sync_issue_tags(
    client: AnkiClient,
    snapshot: list[ExportNote],
    decks: dict[str, str],
    desired: dict[int, set[str]],
    *,
    dry_run: bool = False,
    dedup_targets: dict[int, bool] | None = None,
) -> tuple[int, int]:
    """Only synchronize the reserved namespace; refuse a changed live snapshot."""
    known_ids = {note.note_id for note in snapshot}
    dedup_targets = dedup_targets or {}
    translation_ids = {
        note.note_id for note in snapshot if note.language in ("english", "indonesian")
    }
    if not set(dedup_targets).issubset(translation_ids):
        raise ValueError(
            "Dedup mirroring may only target live English and Indonesian notes"
        )
    if None in known_ids or not set(desired).issubset(known_ids):
        raise ValueError("Tag actions must refer to the fresh live snapshot")
    if any(
        not tag.startswith(ISSUE_PREFIX) for tags in desired.values() for tag in tags
    ):
        raise ValueError("Quality checks may only write their reserved issue tags")
    current = fetch_live_notes(client, decks)
    if _signature(current) != _signature(snapshot):
        raise ValueError(
            "Anki changed during the audit; rerun anki-warehouse check before tagging"
        )
    additions: dict[str, list[int]] = defaultdict(list)
    removals: dict[str, list[int]] = defaultdict(list)
    for note in current:
        assert note.note_id is not None
        existing = {tag for tag in note.tags.split() if tag.startswith(ISSUE_PREFIX)}
        wanted = set(desired.get(note.note_id, set()))
        if note.note_id in dedup_targets:
            if DEDUP_TAG in note.tags.split():
                existing.add(DEDUP_TAG)
            if dedup_targets[note.note_id]:
                wanted.add(DEDUP_TAG)
        for tag in wanted - existing:
            additions[tag].append(note.note_id)
        for tag in existing - wanted:
            removals[tag].append(note.note_id)
    if dry_run:
        return 0, 0
    for tag, ids in sorted(additions.items()):
        client.add_tags(sorted(ids), tag)
    for tag, ids in sorted(removals.items()):
        client.remove_tags(sorted(ids), tag)
    # Verify completed writes without changing any user-authored tags or fields.
    after = fetch_live_notes(client, decks)
    expected_after = []
    for note in snapshot:
        tags = {tag for tag in note.tags.split() if not tag.startswith(ISSUE_PREFIX)}
        tags.update(desired.get(note.note_id or 0, set()))
        expected_tags = " ".join(sorted(tags))
        if note.note_id in dedup_targets:
            expected_tags = _mirrored_tags(expected_tags, dedup_targets[note.note_id])
        expected_after.append(replace(note, tags=expected_tags))
    if _signature(after) != _signature(expected_after) or any(
        {tag for tag in note.tags.split() if tag.startswith(ISSUE_PREFIX)}
        != desired.get(note.note_id or 0, set())
        for note in after
    ):
        raise AnkiClientError(
            "Anki changed or tag verification failed; rerun anki-warehouse check"
        )
    return sum(map(len, additions.values())), sum(map(len, removals.values()))


def validate_project(project: Path) -> None:
    """Reject a missing audit setup before a sync can change Anki."""
    if not (project / "dbt_project.yml").is_file():
        raise ValueError(f"No dbt project at {project}; pass --project-dir")
    if not (project / "profiles.yml").is_file():
        raise ValueError(f"No dbt profiles.yml at {project}; pass --project-dir")
    try:
        import dbt.cli.main  # noqa: F401
    except ImportError as exc:
        raise ValueError(
            "Install warehouse dependencies: pip install -e . -e ./warehouse"
        ) from exc


def _dbt(database: Path, project: Path, command: str) -> int:
    validate_project(project)
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from dbt.cli.main import cli; cli()",
            command,
            "--project-dir",
            str(project),
            "--profiles-dir",
            str(project),
            "--target-path",
            str(project / "target"),
            "--log-path",
            str(project / "logs"),
        ],
        env={
            **os.environ,
            "ANKI_DUCKDB_PATH": str(database.resolve()),
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        },
        check=False,
    ).returncode


def _source_paths(notes: list[ExportNote]) -> set[Path]:
    # Resolve each distinct local input once; Anki provenance is not a file path.
    return {
        Path(source).resolve()
        for source in {note.source_file for note in notes}
        if not source.startswith("anki://")
    }


def _write_flagged_exports(
    notes: list[ExportNote],
    flags: dict[tuple[str, int], set[str]],
    output: Path,
    dedup_targets: dict[tuple[str, int], bool] | None = None,
) -> None:
    dedup_targets = dedup_targets or {}
    source_paths = _source_paths(notes)
    if any(
        (output / "flagged_decks" / f"{lang}.txt").resolve() in source_paths
        for lang in FIELDS
    ):
        raise ValueError("Flagged exports must not overwrite bronze inputs")
    for language, fields in FIELDS.items():
        destination = output / "flagged_decks" / f"{language}.txt"
        selected = [note for note in notes if note.language == language]
        if not selected:
            destination.unlink(missing_ok=True)
            continue
        # Live Anki fields are HTML; a TXT source has one HTML mode per language.
        modes = {note.is_html for note in selected}
        if len(modes) != 1:
            raise ValueError("Cannot export mixed HTML modes within a language")
        include_sequence = any(note.sequence for note in selected)
        with atomic_text(destination) as handle:
            handle.write(
                f"#separator:tab\n#html:{str(selected[0].is_html).lower()}\n"
                f"#notetype column:1\n#deck column:2\n#tags column:{len(fields) + 3 + include_sequence}\n"
            )
            if include_sequence:
                handle.write(f"#sequence column:{len(fields) + 3}\n")
            writer = csv.writer(handle, delimiter="\t")
            for note in selected:
                provenance = (note.source_file, note.source_line)
                source_tags = (
                    _mirrored_tags(note.tags, dedup_targets[provenance])
                    if provenance in dedup_targets
                    else note.tags
                )
                user_tags = [
                    tag
                    for tag in source_tags.split()
                    if not tag.startswith(ISSUE_PREFIX)
                ]
                tags = list(dict.fromkeys(user_tags)) + sorted(
                    flags.get((note.source_file, note.source_line), set())
                )
                writer.writerow(
                    [
                        note.note_type,
                        note.deck_name,
                        *(getattr(note, field) for field in fields),
                        *([note.sequence] if include_sequence else []),
                        " ".join(tags),
                    ]
                )


def validate_output_paths(
    notes: list[ExportNote], database: Path, output: Path
) -> None:
    protected = {database.resolve()} | _source_paths(notes)
    destinations = [output / "quality_issues.csv"] + [
        output / "flagged_decks" / f"{language}.txt" for language in FIELDS
    ]
    if any(
        path.is_relative_to(source) or source.is_relative_to(path)
        for path in map(Path.resolve, destinations)
        for source in protected
    ):
        raise ValueError(
            "Report paths must not overwrite bronze inputs or the database"
        )


@locked("database", "project", "output")
def run_quality_check(
    database: Path,
    project: Path,
    output: Path,
    decks: dict[str, str],
    *,
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    offline: bool = False,
    client: AnkiClient | None = None,
) -> CheckResult:
    try:
        import duckdb
    except ImportError as exc:
        raise ValueError(
            "Install warehouse dependencies: pip install -e . -e ./warehouse"
        ) from exc
    project = project.resolve()
    active_client = client or AnkiClient(anki_url)
    if offline:
        try:
            with duckdb.connect(str(database), read_only=True) as connection:
                rows = connection.execute(
                    "select * exclude (loaded_at) from bronze.anki_notes"
                ).fetchall()
                notes = [ExportNote(*row) for row in rows]
        except duckdb.Error as exc:
            raise ValueError(
                "Load the TXT exports with anki-warehouse load before checking offline"
            ) from exc
    else:
        notes = fetch_live_notes(active_client, decks)
    validate_output_paths(notes, database, output)
    # Replacing also upgrades an older offline snapshot with newly added columns.
    replace_bronze(notes, database)
    if _dbt(database, project, "run") != 0:
        raise ValueError("dbt models failed; no Anki tags changed")
    result_path = project / "target" / "run_results.json"
    result_path.unlink(missing_ok=True)
    test_status = _dbt(database, project, "test")
    if not result_path.is_file():
        raise ValueError("dbt produced no test results; no Anki tags changed")
    try:
        results = json.loads(result_path.read_text())["results"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(
            "dbt returned invalid test results; no Anki tags changed"
        ) from exc
    if (
        test_status not in (0, 1)
        or not isinstance(results, list)
        or not results
        or any(
            not isinstance(item, dict) or item.get("status") not in ("pass", "fail")
            for item in results
        )
    ):
        raise ValueError("dbt tests could not complete; no Anki tags changed")
    flags: dict[tuple[str, int], set[str]] = defaultdict(set)
    desired: dict[int, set[str]] = defaultdict(set)
    dedup_targets: dict[int, bool] = {}
    export_dedup_targets: dict[tuple[str, int], bool] = {}
    with duckdb.connect(str(database), read_only=True) as connection:
        issues = connection.execute(
            "select * from gold.quality_issues order by hanzi_key, language, issue_code"
        )
        with atomic_text(output / "quality_issues.csv") as handle:
            writer = csv.writer(handle)
            writer.writerow(column[0] for column in issues.description)
            issue_count = 0
            while rows := issues.fetchmany(1000):
                writer.writerows(rows)
                issue_count += len(rows)
        for note_id, source_file, source_line, tag in connection.execute(
            "select note_id, source_file, source_line, issue_tag from gold.note_flags"
        ).fetchall():
            flags[(source_file, source_line)].add(tag)
            if note_id is not None:
                desired[note_id].add(tag)
        for note_id, source_file, source_line, enabled in connection.execute(
            "select note_id, source_file, source_line, should_have_token_duplicate from gold.dedup_targets"
        ).fetchall():
            export_dedup_targets[(source_file, source_line)] = enabled
            if note_id is not None:
                dedup_targets[note_id] = enabled
    _write_flagged_exports(notes, flags, output, export_dedup_targets)
    added, removed = (
        (0, 0)
        if offline
        else sync_issue_tags(
            active_client,
            notes,
            decks,
            desired,
            dry_run=dry_run,
            dedup_targets=dedup_targets,
        )
    )
    return CheckResult(
        len(notes),
        issue_count,
        len(flags),
        added,
        removed,
        test_status == 0
        and all(item["status"] == "pass" for item in results)
        and issue_count == 0,
    )
