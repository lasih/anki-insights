"""Small CLI adapters for the public Python operations."""

import hashlib
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Literal

import typer

from .anki import AnkiClientError
from .deduplicate import (
    DedupConfig,
    dedup_texts,
    run_deduplication,
    run_lemma_deduplication,
)
from .frequency import run_frequency_flag, run_frequency_selection
from .invert import InvertConfig, Inverter
from .normalization import LexicalNormalizer
from .paths import ANKI_URL, BACKUPS_DIR, output_directory
from .prune import run_word_flag
from .tokenization import SurfaceTokenizer
from .tokenizers import build_tokenizer, build_vocabulary_tokenizer, language_code
from .vocabulary import (
    export_deck_vocabulary,
    export_lemma_coverage,
    export_missing_words,
    import_frequency_vocabulary,
    vocabulary_path,
)

app = typer.Typer(name="anki-insights", add_completion=False, no_args_is_help=True)


@app.command("warehouse-load")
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
    from .warehouse import DeckExport, load_warehouse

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


@app.command("warehouse-check")
def warehouse_check(
    database: Path = Path("data/warehouse/anki.duckdb"),
    project_dir: Path = Path("dbt"),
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
    from .warehouse.quality import run_quality_check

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


def _deck_slug(deck: str) -> str:
    lowered = deck.lower()
    slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in lowered)
    if slug != lowered:
        slug = f"{slug.strip('_') or 'deck'}_{hashlib.sha256(deck.encode()).hexdigest()[:10]}"
    return slug


@app.command()
def version() -> None:
    """Print package version."""
    try:
        typer.echo(package_version("anki-insights"))
    except PackageNotFoundError:
        typer.echo("unknown (not installed)")


@app.command()
def dedup(
    language: str = "en",
    field: str = "Front",
    deck: str = "",
    anki_url: str = ANKI_URL,
    tag_duplicates: bool = True,
    output_dir: str | None = typer.Option(
        None, help="Report folder; default: data/<language>/reports."
    ),
    cache_path: str | None = typer.Option(
        None,
        help="Write observed tokens as a JSON snapshot; never used to seed deduplication.",
    ),
    normalization: Literal["surface", "lemma"] | None = typer.Option(
        None,
        help="Use shared normalization; lemma mode protects new forms for review. Default keeps legacy behavior.",
    ),
) -> None:
    """Tag notes adding no new vocabulary, or run an offline demo without --deck."""
    if normalization == "lemma":
        if not deck:
            raise typer.BadParameter("Lemma dedup requires --deck")
        if cache_path:
            raise typer.BadParameter(
                "Lemma dedup requires a fresh analysis; omit --cache-path"
            )
        slug = _deck_slug(deck)
        report = (
            output_directory(language, "reports", output_dir)
            / f"dedup_{language_code(language)}_{slug}_lemma_report.csv"
        )
        lemma_result = run_lemma_deduplication(
            DedupConfig(
                anki_url, deck, field, str(report), tag_duplicates=tag_duplicates
            ),
            LexicalNormalizer(language),
        )
        typer.echo(
            f"kept={len(lemma_result.keep_ids)} review={len(lemma_result.review_ids)} "
            f"duplicates={len(lemma_result.duplicate_ids)} report={report}"
        )
        return
    try:
        tokenizer = (
            SurfaceTokenizer(build_vocabulary_tokenizer(language))
            if normalization == "surface"
            else build_tokenizer(language)
        )
    except ImportError as exc:
        raise typer.BadParameter(
            "Missing tokenizer dependency; install with pip install 'anki-insights[nlp]'"
        ) from exc
    except (OSError, ValueError) as exc:
        raise typer.BadParameter(f"Unable to configure tokenizer: {exc}") from exc
    if deck:
        slug = _deck_slug(deck)
        result = run_deduplication(
            DedupConfig(
                anki_url=anki_url,
                deck_name=deck,
                front_field=field,
                export_csv_path=str(
                    output_directory(language, "reports", output_dir)
                    / f"dedup_{slug}_report.csv"
                ),
                tag_duplicates=tag_duplicates,
                token_cache_path=cache_path,
            ),
            tokenizer,
        )
    else:
        result = dedup_texts(["apple banana", "banana apple", "apple pear"], tokenizer)
    typer.echo(f"kept={len(result.keep_ids)} duplicates={len(result.duplicate_ids)}")


@app.command()
def invert(
    source_deck: str = typer.Option(...),
    target_deck: str = typer.Option(...),
    anki_url: str = ANKI_URL,
    front_field: str = "Front",
    back_field: str = "Back",
    model_name: str = "Basic",
    source_tag: str = "copied_source",
    target_tag: str = "copied_inverted",
    backup_root: str = str(BACKUPS_DIR),
) -> None:
    """Back up and copy notes to a target deck with front/back swapped."""
    result = Inverter(
        InvertConfig(
            anki_url=anki_url,
            source_deck=source_deck,
            target_deck=target_deck,
            front_field=front_field,
            back_field=back_field,
            model_name=model_name,
            source_tag=source_tag,
            target_tag=target_tag,
            backup_root=backup_root,
        )
    ).run()
    typer.echo(
        f"found={result['found']} created={result['created']} backup={result['backup']}"
    )


@app.command("deck-vocabulary")
def deck_vocabulary(
    deck: list[str] = typer.Option(..., help="Repeat for all decks in this language."),
    language: str = typer.Option(...),
    field: str = "Front",
    output_dir: Path | None = typer.Option(
        None, help="Inventory folder; default: data/<language>/vocabulary."
    ),
    anki_url: str = ANKI_URL,
    normalization: Literal["surface", "lemma"] = "surface",
) -> None:
    """Save distinct target-language words from Anki without changing notes."""
    result = export_deck_vocabulary(
        deck,
        language,
        field=field,
        output_dir=output_dir,
        anki_url=anki_url,
        normalization=normalization,
    )
    typer.echo(
        f"notes={result.total_notes} empty={result.empty_notes} "
        f"words={len(result.words)} "
        f"output={vocabulary_path(output_dir, language, 'deck')}"
    )


@app.command("frequency-vocabulary")
def frequency_vocabulary(
    source: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    language: str = typer.Option(...),
    output_dir: Path | None = typer.Option(
        None, help="Inventory folder; default: data/<language>/vocabulary."
    ),
    word_column: int | None = typer.Option(
        None, min=1, help="1-based word column; default tokenizes each whole line."
    ),
    delimiter: str | None = typer.Option(
        None, help="Column separator (e.g. tab or comma); default is whitespace."
    ),
    skip_lines: int = typer.Option(0, min=0, help="Skip header lines."),
    limit: int | None = typer.Option(
        None, min=1, help="Keep only the first N distinct normalized words."
    ),
    normalization: Literal["surface", "lemma"] = "surface",
) -> None:
    """Normalize your UTF-8 frequency file into the same format as deck words."""
    separator = (
        {"tab": "\t", "comma": ",", "space": " "}.get(delimiter, delimiter)
        if delimiter is not None
        else None
    )
    words = import_frequency_vocabulary(
        source,
        language,
        output_dir=output_dir,
        word_column=word_column,
        delimiter=separator,
        skip_lines=skip_lines,
        limit=limit,
        normalization=normalization,
    )
    typer.echo(
        f"words={len(words)} output={vocabulary_path(output_dir, language, 'frequent')}"
    )


@app.command("missing-words")
def missing_words(
    language: str = typer.Option(...),
    output_dir: Path | None = typer.Option(
        None, help="Inventory folder; default: data/<language>/vocabulary."
    ),
    limit: int | None = typer.Option(
        None, min=1, help="Compare only the first N distinct frequent words."
    ),
    normalization: Literal["surface", "lemma"] = "surface",
) -> None:
    """Compare saved lists offline and save missing words in frequency order."""
    if normalization == "lemma":
        lexical = export_lemma_coverage(language, output_dir=output_dir, limit=limit)
        coverage = (
            f"{lexical.coverage_percent:.1f}%"
            if lexical.coverage_percent is not None
            else "n/a"
        )
        exact = sum(row.status == "exact" for row in lexical.matches)
        typer.echo(
            f"frequent_words={len(lexical.matches)} exact={exact} "
            f"lemma={lexical.covered_words - exact} related={len(lexical.related_words)} "
            f"missing={len(lexical.missing_words) - len(lexical.related_words)} coverage={coverage} "
            f"output={vocabulary_path(output_dir, language, 'missing')}"
        )
        return
    result = export_missing_words(language, output_dir=output_dir, limit=limit)
    coverage = (
        f"{result.coverage_percent:.1f}%"
        if result.coverage_percent is not None
        else "n/a"
    )
    typer.echo(
        f"deck_words={result.deck_words} frequent_words={result.frequent_words} "
        f"covered={result.covered_words} missing={len(result.missing_words)} "
        f"coverage={coverage} "
        f"output={vocabulary_path(output_dir, language, 'missing')}"
    )


def _flag(
    n: int,
    deck: str,
    field: str,
    anki_url: str,
    dry_run: bool,
    mode: Literal["less_than", "over"],
    language: str | None,
) -> None:
    result = run_word_flag(
        deck,
        n,
        mode,
        front_field=field,
        language=language,
        anki_url=anki_url,
        dry_run=dry_run,
    )
    action = "matched" if dry_run else "tagged"
    typer.echo(f"total={result.total} {action}={len(result.note_ids)} tag={result.tag}")


@app.command("less-than-words")
def less_than_words(
    n: int = typer.Argument(..., min=0),
    deck: str = typer.Option(...),
    field: str = "Front",
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    language: str | None = None,
) -> None:
    """Tag fronts with fewer than N words as less_than_N_words."""
    _flag(n, deck, field, anki_url, dry_run, "less_than", language)


@app.command("over-words")
def over_words(
    n: int = typer.Argument(..., min=0),
    deck: str = typer.Option(...),
    field: str = "Front",
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    language: str | None = None,
) -> None:
    """Tag fronts with more than N words as over_N_words."""
    _flag(n, deck, field, anki_url, dry_run, "over", language)


@app.command("no-frequency-found")
def no_frequency_found(
    deck: str = typer.Option(...),
    language: str = typer.Option(...),
    field: str = "Front",
    output_dir: Path | None = typer.Option(
        None, help="Inventory folder; default: data/<language>/vocabulary."
    ),
    ignore_word: list[str] | None = typer.Option(
        None, help="Additional word to ignore; repeat for multiple words."
    ),
    default_ignores: bool = typer.Option(
        True, help="Ignore the built-in Indonesian connectors and particles."
    ),
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
) -> None:
    """Tag sentences with no eligible frequent words as no_frequency_found."""
    result = run_frequency_flag(
        deck,
        language,
        front_field=field,
        output_dir=output_dir,
        ignore_words=ignore_word or (),
        use_default_ignores=default_ignores,
        anki_url=anki_url,
        dry_run=dry_run,
    )
    action = "matched" if dry_run else "tagged"
    typer.echo(f"total={result.total} {action}={len(result.note_ids)} tag={result.tag}")


@app.command("frequency-dedup")
def frequency_dedup(
    deck: str = typer.Option(...),
    language: str = typer.Option(...),
    field: str = "Front",
    output_dir: Path | None = typer.Option(None, help="Frequency inventory folder."),
    report_path: Path | None = typer.Option(
        None, help="CSV path; default: data/<language>/reports/frequency_selection.csv."
    ),
    ignore_word: list[str] | None = typer.Option(
        None, help="Additional frequency entry to ignore; repeatable."
    ),
    default_ignores: bool = True,
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
) -> None:
    """Keep sentences adding frequent vocabulary using exact/lemma coverage rules."""
    result = run_frequency_selection(
        deck,
        language,
        front_field=field,
        output_dir=output_dir,
        report_path=report_path,
        ignore_words=ignore_word or (),
        use_default_ignores=default_ignores,
        anki_url=anki_url,
        dry_run=dry_run,
    )
    action = "matched" if dry_run else "tagged"
    report = (
        report_path or output_directory(language, "reports") / "frequency_selection.csv"
    )
    typer.echo(
        f"total={len(result.rows)} kept={len(result.keep_ids)} "
        f"{action}={len(result.redundant_ids)} tag=frequency_duplicate "
        f"covered_before={len(result.covered_words_before)} covered_after={len(result.covered_words)} "
        f"frequent_words={result.total_frequent_words} coverage_verified=true report={report}"
    )


def main(argv: list[str] | None = None) -> None:
    try:
        app(args=argv)
    except ImportError as exc:
        typer.echo(
            "Error: install tokenizer dependencies with pip install 'anki-insights[nlp]'",
            err=True,
        )
        raise SystemExit(1) from exc
    except (AnkiClientError, OSError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
