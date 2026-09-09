"""Typer application and shared command helpers."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any, TypeVar, cast

import typer

from anki_insights.anki import AnkiClientError
from anki_insights.tokenizers import Tokenizer, build_tokenizer

app = typer.Typer(
    name="anki-insights",
    add_completion=False,
    no_args_is_help=True,
    help="Deduplicate, invert, and prune your Anki decks.",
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


def main(argv: list[str] | None = None) -> None:
    """Console entry point for the ``anki-insights`` script."""
    app(args=argv)
