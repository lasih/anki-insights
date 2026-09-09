"""``invert`` command: create reversed copies of notes."""

from __future__ import annotations

import json

import typer

from anki_insights.cli.app import _errors, app
from anki_insights.core.invert import InvertConfig, Inverter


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
    batch_size: int = typer.Option(500, min=1),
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
            batch_size=batch_size,
            dry_run=not apply,
        )
    ).run()
    typer.echo(json.dumps(result, ensure_ascii=False))
