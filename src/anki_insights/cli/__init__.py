"""Command line interface for anki-insights.

Importing this package registers all commands on the shared ``app``; the
``anki-insights`` console script resolves ``main`` from here.
"""

# Import command modules so their decorators register on ``app``.
from anki_insights.cli import dedup, invert, prune  # noqa: F401
from anki_insights.cli.app import app, main

__all__ = ["app", "main"]
