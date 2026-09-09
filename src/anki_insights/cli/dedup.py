"""``dedup`` command: flag notes that introduce no new vocabulary."""

from __future__ import annotations

from pathlib import Path

import typer

from anki_insights.cli.app import _errors, _resolve_tokenizer, app
from anki_insights.core.collection import load_notes, require_fields
from anki_insights.core.deduplicate import (
    DedupConfig,
    Deduplicator,
    export_csv,
    run_deduplication,
)
from anki_insights.core.models import AnkiNote
from anki_insights.utils import safe_filename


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
