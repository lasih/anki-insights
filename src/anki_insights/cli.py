"""Offline-first command line workflows for Anki language collections."""

from __future__ import annotations

import functools
import json
import os
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any, Callable, TypeVar, cast

import typer

from .anki import AnkiClient, AnkiClientError
from .collection import load_notes, require_fields, snapshot_notes, validate_notes
from .config import load_profiles
from .deduplicate import (
    AnkiNote,
    DedupConfig,
    Deduplicator,
    export_csv,
    run_deduplication,
)
from .insights import analyze_deck
from .invert import InvertConfig, Inverter
from .planner import plan_study
from .prune import PruneConfig, prune_long_cards
from .reports import write_report
from .tokenizers import Tokenizer, build_tokenizer
from .utils import safe_filename, save_json, search_term

app = typer.Typer(
    name="anki-insights",
    add_completion=False,
    no_args_is_help=True,
    help="Understand your vocabulary. Improve your English and Mandarin decks.",
    pretty_exceptions_enable=False,
)
F = TypeVar("F", bound=Callable[..., Any])


def _errors(function: F) -> F:
    @functools.wraps(function)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        try:
            return function(*args, **kwargs)
        except (AnkiClientError, OSError, ValueError, ImportError) as exc:
            typer.echo(f"Error: {exc}", err=True)
            raise typer.Exit(1) from exc

    return cast(F, wrapped)


def _resolve_tokenizer(language: str) -> Tokenizer:
    try:
        return build_tokenizer(language)
    except (OSError, ValueError, ImportError) as exc:
        raise typer.BadParameter(f"Unable to configure '{language}': {exc}") from exc


def _client(url: str) -> AnkiClient:
    return AnkiClient(url, api_key=os.environ.get("ANKI_CONNECT_API_KEY"))


def _notes(deck: str, input_path: Path | None, field: str, url: str) -> list[Any]:
    if bool(deck) == bool(input_path):
        raise ValueError("Choose exactly one of --deck or --input")
    if input_path:
        notes = load_notes(input_path, field)
    else:
        with _client(url) as client:
            notes = validate_notes(
                client.get_notes(client.find_notes(search_term("deck", deck)))
            )
    require_fields(notes, field)
    return notes


@app.command()
def version() -> None:
    """Print the installed package version."""
    try:
        typer.echo(package_version("anki-insights"))
    except PackageNotFoundError:
        typer.echo("2.0.0+source")


@app.command()
@_errors
def doctor(
    language: str = "en",
    anki_url: str = "http://localhost:8765",
    offline: bool = typer.Option(
        False, "--offline", help="Check the tokenizer without connecting to Anki."
    ),
) -> None:
    """Check tokenizer readiness and the AnkiConnect connection."""
    tokenizer = _resolve_tokenizer(language)
    sample = (
        "我正在学习中文。"
        if language in {"zh", "cn", "mandarin", "chinese"}
        else "Learning words together."
    )
    typer.echo(f"Tokenizer: {type(tokenizer).__name__}")
    typer.echo(f"Sample tokens: {', '.join(sorted(tokenizer.tokenize(sample)))}")
    if hasattr(tokenizer, "uses_lemmas"):
        status = "enabled" if tokenizer.uses_lemmas else "unavailable (surface words)"
        typer.echo(f"Lemmatization: {status}")
    if not offline:
        with _client(anki_url) as client:
            typer.echo(f"AnkiConnect API: {client.version()}")
            typer.echo(f"Decks: {len(client.deck_names())}")


@app.command()
@_errors
def decks(anki_url: str = "http://localhost:8765") -> None:
    """List deck names for use with --deck."""
    with _client(anki_url) as client:
        for name in sorted(client.deck_names()):
            typer.echo(name)


@app.command()
@_errors
def models(anki_url: str = "http://localhost:8765") -> None:
    """List note types and their field names."""
    with _client(anki_url) as client:
        for name in sorted(client.model_names()):
            typer.echo(f"{name}: {', '.join(client.model_field_names(name))}")


@app.command()
@_errors
def analyze(
    deck: str = "",
    input_path: Path | None = typer.Option(None, "--input"),
    language: str = "en",
    field: str = "Front",
    back_field: str = "Back",
    reference: Path | None = typer.Option(
        None, "--reference", help="Notes containing vocabulary to compare against."
    ),
    max_words: int = typer.Option(20, min=1),
    output_dir: Path = Path("reports/insights"),
    anki_url: str = "http://localhost:8765",
) -> None:
    """Generate an offline HTML dashboard, JSON insights, and dedup CSV. Read-only."""
    notes = _notes(deck, input_path, field, anki_url)
    report = analyze_deck(
        notes,
        _resolve_tokenizer(language),
        title=deck or (input_path.stem if input_path else "Deck insights"),
        language=language,
        front_field=field,
        back_field=back_field,
        max_words=max_words,
        reference_notes=load_notes(reference, field) if reference else None,
    )
    paths = write_report(report, output_dir)
    typer.echo(
        f"notes={report.total_notes} vocabulary={report.vocabulary_size} "
        f"redundant={len(report.deduplication.duplicate_ids)} "
        f"exact_groups={len(report.exact_groups)}"
    )
    for kind, path in paths.items():
        typer.echo(f"{kind}: {path}")


@app.command()
@_errors
def run(
    config: Path = Path("anki-insights.toml"),
    profile: str = typer.Option(
        "", "--profile", help="Run one named profile; default is all."
    ),
) -> None:
    """Generate reports from saved English/Mandarin profiles. Read-only."""
    profiles = load_profiles(config)
    if profile:
        profiles = [item for item in profiles if item.name == profile]
        if not profiles:
            raise ValueError(f"Unknown profile: {profile}")
    for item in profiles:
        typer.echo(f"Profile: {item.name}")
        analyze(
            deck=item.deck,
            input_path=item.input_path,
            language=item.language,
            field=item.field,
            back_field=item.back_field,
            reference=item.reference,
            max_words=item.max_words,
            output_dir=item.output_dir,
            anki_url=item.anki_url,
        )


@app.command()
@_errors
def plan(
    input_path: Path = typer.Option(..., "--input"),
    reference: Path = typer.Option(..., "--reference"),
    language: str = "en",
    field: str = "Front",
    back_field: str = "Back",
    limit: int = typer.Option(10, min=1),
    max_new: int = typer.Option(1, min=1),
    output: Path = Path("reports/study-plan.json"),
) -> None:
    """Choose a short sequence of prompts that each introduce a little vocabulary."""
    result = plan_study(
        load_notes(input_path, field),
        load_notes(reference, field),
        _resolve_tokenizer(language),
        limit=limit,
        max_new_tokens=max_new,
        front_field=field,
        back_field=back_field,
    )
    save_json(str(output), result.to_dict())
    typer.echo(
        f"selected={len(result.items)} new_tokens={len(result.introduced_tokens)}"
    )
    for item in result.items:
        typer.echo(f"{item.note_id}\t{item.text}\t+{', '.join(item.new_tokens)}")
    typer.echo(f"json: {output}")


@app.command()
@_errors
def dedup(
    language: str = "en",
    field: str = "Front",
    deck: str = "",
    anki_url: str = "http://localhost:8765",
    tag_duplicates: bool = False,
    output_dir: str = "reports",
    cache_path: str | None = None,
    input_path: Path | None = typer.Option(None, "--input"),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Suppress tagging and cache updates."
    ),
    duplicate_tag: str = "token_duplicate",
) -> None:
    """Find notes introducing no new vocabulary. Tag only with --tag-duplicates."""
    if deck and input_path:
        raise ValueError("Choose --deck or --input, not both")
    tokenizer = _resolve_tokenizer(language)
    if deck:
        config = DedupConfig(
            anki_url=anki_url,
            deck_name=deck,
            front_field=field,
            export_csv_path=str(
                Path(output_dir) / f"dedup_{safe_filename(deck).lower()}_report.csv"
            ),
            tag_duplicates=tag_duplicates,
            duplicate_tag=duplicate_tag,
            token_cache_path=cache_path,
            dry_run=dry_run,
        )
        result = run_deduplication(config, tokenizer)
    else:
        if cache_path or tag_duplicates:
            raise ValueError("--cache-path and --tag-duplicates require --deck")
        notes: list[AnkiNote] = (
            load_notes(input_path, field)
            if input_path
            else [
                {
                    "noteId": 1,
                    "fields": {
                        field: {
                            "value": "你好世界"
                            if language in {"zh", "cn", "mandarin"}
                            else "hello world"
                        }
                    },
                },
                {
                    "noteId": 2,
                    "fields": {
                        field: {
                            "value": "你好世界"
                            if language in {"zh", "cn", "mandarin"}
                            else "hello world"
                        }
                    },
                },
            ]
        )
        require_fields(notes, field)
        result = Deduplicator(tokenizer, field).analyze(notes)
        export_csv(result.rows, str(Path(output_dir) / "dedup_offline_report.csv"))
    typer.echo(f"kept={len(result.keep_ids)} duplicates={len(result.duplicate_ids)}")


@app.command()
@_errors
def snapshot(
    deck: str = typer.Option(..., "--deck"),
    output_dir: str = "backup",
    anki_url: str = "http://localhost:8765",
) -> None:
    """Export note content as JSON (does not include media or scheduling)."""
    with _client(anki_url) as client:
        notes = validate_notes(
            client.get_notes(client.find_notes(search_term("deck", deck)))
        )
    typer.echo(snapshot_notes(notes, output_dir, "export"))


@app.command()
@_errors
def invert(
    source_deck: str = typer.Option(..., "--source-deck"),
    target_deck: str = typer.Option(..., "--target-deck"),
    anki_url: str = "http://localhost:8765",
    source_tag: str = "copied_source",
    target_tag: str = "copied_inverted",
    model_name: str = "Basic",
    front_field: str = "Front",
    back_field: str = "Back",
    backup_root: str = "backup",
    apply: bool = typer.Option(
        False, "--apply", help="Create the previewed inverted notes."
    ),
) -> None:
    """Preview reversed notes for production practice; --apply creates them."""
    result = Inverter(
        InvertConfig(
            anki_url=anki_url,
            source_deck=source_deck,
            target_deck=target_deck,
            source_tag=source_tag,
            target_tag=target_tag,
            model_name=model_name,
            front_field=front_field,
            back_field=back_field,
            backup_root=backup_root,
            dry_run=not apply,
        )
    ).run()
    typer.echo(json.dumps(result, ensure_ascii=False))


@app.command()
@_errors
def prune(
    deck: str = typer.Option(..., "--deck"),
    max_words: int = typer.Option(10, min=1),
    anki_url: str = "http://localhost:8765",
    front_field: str = "Front",
    back_field: str = "Back",
    language: str | None = None,
    backup_root: str = "backup",
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Force a preview even with --apply."
    ),
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Delete flagged notes and all their cards after a snapshot.",
    ),
) -> None:
    """Preview overly long notes; --apply deletes notes and ALL their cards."""
    result = prune_long_cards(
        PruneConfig(
            anki_url=anki_url,
            deck_name=deck,
            max_words=max_words,
            front_field=front_field,
            back_field=back_field,
            dry_run=dry_run or not apply,
            language=language,
            backup_root=backup_root,
        )
    )
    typer.echo(
        f"checked={result.checked} "
        f"{'would_remove' if result.dry_run else 'removed'}={len(result.removed_ids)}"
    )
    for item in result.candidates:
        typer.echo(f"{item.note_id}\t{item.field_name}\t{item.word_count}\t{item.text}")
    if result.backup:
        typer.echo(f"snapshot: {result.backup}")


def main(argv: list[str] | None = None) -> None:
    app(args=argv)


if __name__ == "__main__":
    main()
