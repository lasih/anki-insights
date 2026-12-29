"""Publish complete UTF-8 reports without truncating the previous version."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_report(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    target = path.resolve()  # Follow existing report symlinks.
    if target.exists() and not os.access(target, os.W_OK):
        raise PermissionError(f"Cannot replace read-only report: {target}")
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.writelines(lines)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
