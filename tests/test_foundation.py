"""Audit the published import as an unprotected draft, independently of Anki."""

import csv
import html
import json
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = (
    ROOT / "skills/how-to-create-natural-minimal-deck-from-freq-list/scripts/audit.py"
)


def test_australian_foundation(tmp_path, monkeypatch, capsys):
    path = ROOT / "data/english/decks/en-AU-to-es/foundation.tsv"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[:6] == [
        "#separator:tab",
        "#html:true",
        "#notetype:Basic",
        "#deck:🇦🇺",
        "#tags:foundation",
        "#columns:Front\tBack",
    ]
    notes = []
    for nid, (front, back) in enumerate(
        csv.reader(lines[6:], delimiter="\t", strict=True), 1
    ):
        assert front and back and not front.startswith("#")
        # Anki stores these fields as HTML. Keep apostrophes literal for AnkiDroid.
        for value in (front, back):
            assert value == html.escape(html.unescape(value), quote=False)
        assert front == front.strip() and back == back.strip()
        assert front.endswith("?") == ("¿" in back)
        notes.append(
            {
                "noteId": nid,
                "tags": [],
                "cards": [],
                "fields": {"Front": {"value": front}, "Back": {"value": back}},
            }
        )
    (tmp_path / "notes.json").write_text(json.dumps(notes), encoding="utf-8")
    (tmp_path / "cards.json").write_text("[]", encoding="utf-8")
    # Audit this level independently of the combined live English checklist.
    foundation = ROOT / "data/english/sources/frequent_words.txt"
    (tmp_path / "lists.json").write_text(
        json.dumps({"en": str(foundation)}), encoding="utf-8"
    )
    (tmp_path / "workflow.json").write_text(
        json.dumps({"decks": {"en": "🇦🇺"}, "word_lists": "lists.json"}),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(AUDIT),
            "en",
            "notes.json",
            "cards.json",
            "report",
        ],
    )
    runpy.run_path(str(AUDIT), run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    plan = report["plan"]
    assert plan["targets"] == plan["covered"] == 3065
    assert plan["selected"] == plan["mandatory"] == len(notes) == 1721
    assert plan["exact"] and not plan["protected"] and not plan["shortfalls"]
    assert not report["missing"] and not plan["review"]
    counts = report["provisional_counts"]["selected"]
    assert [counts[key] for key in ("affirmative", "negative", "question")] == [
        573,
        574,
        574,
    ]
    with open("report/audit.tsv", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert len(rows) == len(notes)
    assert not [r for r in rows if r["check"] or not r["depends_on_note"]]
    with open("report/forms.tsv", encoding="utf-8", newline="") as stream:
        forms = {
            r["form"]: int(r["selected"])
            for r in csv.DictReader(stream, delimiter="\t")
        }
    assert forms["hadn't"] == 36
    assert forms["she'd"] == 5
    assert forms["they'd"] == 2
    assert forms["he'll"] == 2
    with open("report/form-examples.tsv", encoding="utf-8", newline="") as stream:
        examples = list(csv.DictReader(stream, delimiter="\t"))
    assert len({r["note_id"] for r in examples if r["form"] == "they'd"}) == 2
