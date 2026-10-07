"""Three-deck warehouse commands."""

from pathlib import Path

import typer

from anki_insights.anki import AnkiClient, AnkiClientError
from anki_insights.paths import ANKI_URL

from .bronze import DATABASE, DECKS, EXPORT_DIR, discover_decks
from .locking import locked

app = typer.Typer(name="anki-warehouse", add_completion=False, no_args_is_help=True)


@app.command("sync-indonesian")
def warehouse_sync_indonesian(
    source_deck: str = "🇮🇩",
    english_deck: str = "🇮🇩::🇦🇺",
    backup_dir: Path = Path("data/shared/backups"),
    anki_url: str = ANKI_URL,
    dry_run: bool = typer.Option(
        False, help="Save the dedup report and inversion plan without changing Anki."
    ),
) -> None:
    """Deduplicate Indonesian, regenerate Sequence, and reconcile English inverses."""
    from .indonesian import ISSUE_PREFIX, run_indonesian_sync

    result = run_indonesian_sync(
        AnkiClient(anki_url),
        source_deck=source_deck,
        target_deck=english_deck,
        backup_dir=backup_dir,
        dry_run=dry_run,
    )
    typer.echo(
        f"sources={result.sources} matched={result.matched} updated={result.updated} "
        f"created={result.created} duplicates={result.duplicates} orphans={result.orphans} "
        f"issues={result.issues} flagged={result.flagged} skipped={result.skipped} "
        f"dry_run={dry_run} run={result.run_dir.resolve()}"
    )
    if result.flagged:
        label = "Issue tag preview" if dry_run else "Review in Anki"
        typer.echo(f"{label}: tag:{ISSUE_PREFIX}*")


@app.command("load")
@locked("database", "bronze_dir")
def warehouse_load(
    mandarin: Path | None = None,
    english: Path | None = None,
    indonesian: Path | None = None,
    database: Path = DATABASE,
    mandarin_deck: str | None = None,
    english_deck: str | None = None,
    indonesian_deck: str | None = None,
    anki_url: str = ANKI_URL,
    bronze_dir: Path = EXPORT_DIR,
    offline: bool = False,
) -> None:
    """Discover flag decks and load live Anki into bronze; TXT input is optional."""
    from . import DeckExport, load_warehouse
    from .bronze import fetch_live_notes, save_live_bronze

    overrides = {
        "mandarin": mandarin_deck,
        "english": english_deck,
        "indonesian": indonesian_deck,
    }
    paths = {"mandarin": mandarin, "english": english, "indonesian": indonesian}
    if offline or any(path is not None for path in paths.values()):
        counts = load_warehouse(
            [
                DeckExport(
                    language,
                    path or EXPORT_DIR / f"{language}.txt",
                    overrides[language] or DECKS[language],
                )
                for language, path in paths.items()
            ],
            database,
        )
    else:
        client = AnkiClient(anki_url)
        decks = discover_decks(client, overrides)
        counts = save_live_bronze(fetch_live_notes(client, decks), database, bronze_dir)
    typer.echo(" ".join(f"{language}={count}" for language, count in counts.items()))
    typer.echo(f"database={database.resolve()}")


@app.command("sync")
@locked("database", "bronze_dir", "project_dir", "output_dir")
def warehouse_sync(
    database: Path = DATABASE,
    bronze_dir: Path = EXPORT_DIR,
    backup_dir: Path = Path("data/shared/backups"),
    project_dir: Path = Path("warehouse/dbt"),
    output_dir: Path = Path("data/gold"),
    anki_url: str = ANKI_URL,
    mandarin_deck: str | None = None,
    english_deck: str | None = None,
    indonesian_deck: str | None = None,
    dry_run: bool = typer.Option(
        False, help="Save snapshot and change plan without writing to Anki."
    ),
) -> None:
    """Fill 中文 pinyin, synchronize Lang counterparts, and run the quality audit."""
    from .bronze import fetch_live_notes, save_live_bronze
    from .quality import run_quality_check, validate_output_paths, validate_project
    from .sync import run_sync

    if not dry_run:
        validate_project(project_dir)
        validate_output_paths([], database, output_dir)
    client = AnkiClient(anki_url)
    overrides = {
        "mandarin": mandarin_deck,
        "english": english_deck,
        "indonesian": indonesian_deck,
    }
    result = run_sync(
        client,
        database,
        decks=overrides,
        bronze_dir=bronze_dir,
        backup_dir=backup_dir,
        dry_run=dry_run,
    )
    typer.echo(
        f"updated={result.updated} created={result.created} duplicates={result.duplicates} dry_run={dry_run} run={result.run_dir.resolve()}"
    )
    if not dry_run:
        decks = discover_decks(client, overrides)
        checked = run_quality_check(
            database, project_dir, output_dir, decks, client=client
        )
        save_live_bronze(fetch_live_notes(client, decks), database, bronze_dir)
        typer.echo(f"issues={checked.issue_count} reports={output_dir.resolve()}")
        if not checked.success:
            raise typer.Exit(1)


@app.command("check")
@locked("database", "project_dir", "output_dir")
def warehouse_check(
    database: Path = DATABASE,
    project_dir: Path = Path("warehouse/dbt"),
    output_dir: Path = Path("data/gold"),
    anki_url: str = ANKI_URL,
    mandarin_deck: str | None = None,
    english_deck: str | None = None,
    indonesian_deck: str | None = None,
    dry_run: bool = typer.Option(
        False, help="Audit live decks and preview tags without changing Anki."
    ),
    offline: bool = typer.Option(
        False,
        help="Audit the loaded TXT snapshot and emit flagged copies; no Anki connection.",
    ),
) -> None:
    """Build medallion models, test, and refresh issue-specific tags in Anki."""
    from .quality import run_quality_check

    overrides = {
        "mandarin": mandarin_deck,
        "english": english_deck,
        "indonesian": indonesian_deck,
    }
    decks = (
        {language: value or DECKS[language] for language, value in overrides.items()}
        if offline
        else discover_decks(AnkiClient(anki_url), overrides)
    )
    result = run_quality_check(
        database,
        project_dir,
        output_dir,
        decks,
        anki_url=anki_url,
        dry_run=dry_run,
        offline=offline,
    )
    typer.echo(
        f"notes={result.total_notes} issues={result.issue_count} "
        f"flagged_notes={result.flagged_notes} added_tags={result.added_tags} "
        f"removed_tags={result.removed_tags} reports={output_dir.resolve()}"
    )
    if not result.success:
        raise typer.Exit(1)


def main(argv: list[str] | None = None) -> None:
    try:
        app(args=argv)
    except (AnkiClientError, OSError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
