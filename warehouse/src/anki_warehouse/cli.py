"""Three-deck warehouse commands."""

from pathlib import Path

import typer

from anki_insights.anki import AnkiClientError
from anki_insights.paths import ANKI_URL

app = typer.Typer(name="anki-warehouse", add_completion=False, no_args_is_help=True)


@app.command("load")
def warehouse_load(
    mandarin: Path = Path("data/bronze/anki/mandarin.txt"),
    english: Path = Path("data/bronze/anki/english.txt"),
    indonesian: Path = Path("data/bronze/anki/indonesian.txt"),
    database: Path = Path("data/warehouse/anki.duckdb"),
    mandarin_deck: str = "🇨🇳",
    english_deck: str = "🇦🇺",
    indonesian_deck: str = "🇮🇩",
) -> None:
    """Load three Anki text exports into DuckDB for the dbt views and audits."""
    from . import DeckExport, load_warehouse

    counts = load_warehouse(
        [
            DeckExport("mandarin", mandarin, mandarin_deck),
            DeckExport("english", english, english_deck),
            DeckExport("indonesian", indonesian, indonesian_deck),
        ],
        database,
    )
    typer.echo(" ".join(f"{language}={count}" for language, count in counts.items()))
    typer.echo(f"database={database.resolve()}")


@app.command("check")
def warehouse_check(
    database: Path = Path("data/warehouse/anki.duckdb"),
    project_dir: Path = Path("warehouse/dbt"),
    output_dir: Path = Path("data/gold"),
    anki_url: str = ANKI_URL,
    mandarin_deck: str = "🇨🇳",
    english_deck: str = "🇦🇺",
    indonesian_deck: str = "🇮🇩",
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

    result = run_quality_check(
        database,
        project_dir,
        output_dir,
        {
            "mandarin": mandarin_deck,
            "english": english_deck,
            "indonesian": indonesian_deck,
        },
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
