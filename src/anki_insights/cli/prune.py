"""``prune`` command: remove overly long notes."""

from __future__ import annotations

import typer

from anki_insights.cli.app import _errors, app
from anki_insights.core.prune import PruneConfig, prune_long_cards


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
