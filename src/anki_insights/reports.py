"""Portable, self-contained reports with no network assets or telemetry."""

from __future__ import annotations

from html import escape
from importlib.resources import files
from pathlib import Path
from string import Template

from .deduplicate import export_csv
from .insights import DeckInsights
from .utils import save_json


def render_html(report: DeckInsights) -> str:
    statuses = {row["note_id"]: row["status"] for row in report.deduplication.rows}
    rows = []
    for note in report.notes:
        status = statuses[note.note_id]
        flags = " ".join(
            f'<span class="pill">{escape(s.replace("_", " "))}</span>'
            for s in note.issues
        )
        rows.append(
            f'<tr data-status="{status}"><td>{note.note_id}<small>{status}</small></td>'
            f"<td>{escape(note.text)}<small>{escape(note.translation)}</small></td>"
            f"<td>{escape(', '.join(note.new_tokens)) or '—'}</td>"
            f"<td>{note.word_count}</td><td>{flags or '—'}</td></tr>"
        )
    metrics = [
        (report.total_notes, "Notes analyzed"),
        (report.vocabulary_size, "Distinct vocabulary"),
        (len(report.deduplication.keep_ids), "Introduce vocabulary¹"),
        (len(report.exact_groups), "Repeated-text groups"),
    ]
    cards = "".join(
        f'<div class="card"><strong>{value:,}</strong><span>{label}</span></div>'
        for value, label in metrics
    )
    issues = (
        "".join(
            f'<span class="pill">{escape(name.replace("_", " "))}: {count}</span>'
            for name, count in report.issue_counts.items()
        )
        or "No quality flags found."
    )
    vocab = "".join(
        f'<span class="pill">{escape(token)} · {count}</span>'
        for token, count in list(report.token_frequency.items())[:100]
    )
    exact = (
        "; ".join(", ".join(str(i) for i in group) for group in report.exact_groups)
        or "None"
    )
    title = escape(report.title)
    assets = files("anki_insights").joinpath("templates")
    return Template(
        assets.joinpath("report.html").read_text(encoding="utf-8")
    ).substitute(
        title=title,
        style=assets.joinpath("report.css").read_text(encoding="utf-8"),
        script=assets.joinpath("report.js").read_text(encoding="utf-8"),
        language=escape(report.language),
        cards=cards,
        covered=f"{report.covered_vocabulary:,}",
        vocabulary_size=f"{report.vocabulary_size:,}",
        novel=f"{len(report.novel_vocabulary):,}",
        reference_size=f"{report.reference_vocabulary_size:,}",
        vocab=vocab,
        issues=issues,
        exact=exact,
        total=report.total_notes,
        rows="".join(rows),
    )


def write_report(report: DeckInsights, output_dir: str | Path) -> dict[str, str]:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    paths = {
        kind: str(root / name)
        for kind, name in [
            ("html", "index.html"),
            ("json", "insights.json"),
            ("csv", "dedup.csv"),
        ]
    }
    save_json(paths["json"], report.to_dict())
    export_csv(report.deduplication.rows, paths["csv"])
    Path(paths["html"]).write_text(render_html(report), encoding="utf-8")
    return paths
