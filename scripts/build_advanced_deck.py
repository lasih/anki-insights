"""Prepare and audit offline Australian English drafts. See docs/advanced.md."""

import argparse
import csv
import html
import io
import json
import math
import re
from collections import Counter
from pathlib import Path

from anki_insights.frequency.quality import Preferences, Quality
from anki_insights.frequency.selection import Candidate, select
from anki_insights.languages.english import English
from anki_insights.languages.english_practice import (
    CORE,
    PRACTICE_MINIMUM,
    contraction_tokens,
    practice_rows,
    sense_errors,
)
from anki_insights.text import front_text

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/english"
FOUNDATION = DATA / "decks/en-AU-to-es/foundation.tsv"
MASTER = DATA / "sources/australian_10000.txt"
SIZE = 2000
FIELDS = [
    "id",
    "front",
    "back",
    "targets",
    "type",
    "grammar",
    "topic",
    "english",
    "spanish",
    "meanings",
    "reason",
]
GRAMMAR_MINIMUM = PRACTICE_MINIMUM
REVIEW_CONTENT = ["id", "front", "back", "type", "targets", "grammar"]
CHECKS = [
    "spoken_au",
    "time_context",
    "contractions",
    "grammar_checked",
    "independent_es_mx",
]
REVIEW_FIELDS = [*REVIEW_CONTENT, "editor", "reviewer", *CHECKS]
KINDS = ("affirmative", "negative", "question")
GRAMMAR = [
    "present-simple",
    "present-continuous",
    "present-perfect",
    "present-perfect-continuous",
    "past-simple",
    "past-continuous",
    "past-perfect",
    "past-perfect-continuous",
    "future-simple",
    "future-continuous",
    "future-perfect",
    "future-perfect-continuous",
    "zero-conditional",
    "first-conditional",
    "second-conditional",
    "third-conditional",
    "mixed-conditional",
    "passive",
    "reported-speech",
    "indirect-question",
    "tag-question",
    "negative-question",
    "imperative",
    "request",
    "advice",
    "suggestion",
    "prohibition",
    "modal-perfect",
    "obligation",
    "preference",
    "regret",
    "deduction",
    "past-habit",
    "get-used-to",
    "going-to",
    "causative",
    "relative-clause",
    "gerund",
    "infinitive",
    "comparison",
    "quantifier",
    "phrasal-verb",
    "article",
    "preposition",
    "emphasis",
    "inversion",
    "subjunctive",
    "ellipsis",
    "id-had",
    "id-would",
]


def read_words(path):
    return path.read_text(encoding="utf-8").splitlines()


def save_table(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def key(text):
    return " ".join(text.lower().replace("’", "'").split())


def batch_count(queue):
    return math.ceil(len(queue) / SIZE)


def baseline():
    english = English()
    targets = english.read_source(MASTER.read_text(encoding="utf-8"))
    if len(targets) != 10000 or targets != set(read_words(MASTER)):
        raise ValueError("Check the 10K list and English model")
    quality = Quality("en", targets, Preferences())
    match = english.frequency_matcher(targets, quality.exclusions)
    pairs = list(csv.reader(read_words(FOUNDATION)[6:], delimiter="\t"))
    fronts, backs = zip(*pairs)
    covered = set().union(*match([front_text(f) for f in fronts]))
    if set(read_words(DATA / "sources/frequent_words.txt")) - covered:
        raise ValueError("Foundation coverage has changed")
    return (
        targets - covered,
        match,
        quality,
        set(map(key, fronts)),
        set(map(key, backs)),
    )


def initialise(folder, missing):
    # Only initialisation requires the same ranking inputs as the list builder.
    from build_english_words import PRIORITY, ranked_words

    ranked = ranked_words(set(read_words(DATA / "sources/frequent_words.txt")))
    rank = {w: i for i, w in enumerate(ranked)}
    queue = sorted(
        missing, key=lambda w: (w not in PRIORITY, rank.get(w, len(rank)), w)
    )
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "queue.txt").write_text(
        "".join(w + "\n" for w in queue), encoding="utf-8"
    )
    for number in range(1, batch_count(queue) + 1):
        save_table(folder / f"batch-{number:02}.tsv", FIELDS, [])


def read_drafts(folder, count):
    rows = []
    ids = set()
    for number in range(1, count + 1):
        path = folder / f"batch-{number:02}.tsv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t", strict=True)
            if reader.fieldnames != FIELDS:
                raise ValueError(f"Incorrect columns in {path}")
            for row in reader:
                if (
                    None in row
                    or None in row.values()
                    or not row["id"]
                    or row["id"] in ids
                ):
                    raise ValueError(
                        f"Check columns or duplicate ID at {path}:{reader.line_num}"
                    )
                ids.add(row["id"])
                rows.append(dict(row, batch=number))
    return rows


def check(row, matches, fronts, backs):
    front, back = row["front"], row["back"]
    problems = []
    for field, text, known in (("front", front, fronts), ("back", back, backs)):
        if (
            not text.strip()
            or text != text.strip()
            or text.endswith(".")
            or re.search(r"[<>\t\r\n]|\[sound:", text, re.IGNORECASE)
        ):
            problems.append(f"check {field}")
        if key(text) in known:
            problems.append(f"duplicate {field}")
    question = front.endswith("?")
    if (
        row["type"] not in KINDS
        or question != (row["type"] == "question")
        or question != back.endswith("?")
        or question != ("¿" in back)
    ):
        problems.append("check sentence type or question marks")
    intended = set(row["targets"].split())
    if not intended or not intended <= matches:
        problems.append("check targets: " + " ".join(sorted(intended - matches)))
    for field in ("grammar", "topic", "reason"):
        if not row[field].strip():
            problems.append("missing " + field)
    for field in ("english", "spanish", "meanings"):
        if row[field] != "ok":
            problems.append("review " + field)
    problems.extend(sense_errors(front, row["grammar"]))
    return problems


def metrics(rows):
    counts = Counter()
    for row in rows:
        words = key(row["front"]).split()
        counts["type", row["type"]] += 1
        counts["topic", row["topic"]] += 1
        counts["opening", " ".join(words[:2])] += 1
        counts["length", str(len(words))] += 1
        for tag in set(row["grammar"].split()):
            counts["grammar", tag] += 1
        for token in set(contraction_tokens(row["front"])).intersection(CORE):
            counts["contraction", token] += 1
    return counts


def coverage_rows(queue, kept):
    examples = {word: [] for word in queue}
    for row in kept:
        for word in set(row["targets"].split()):
            examples[word].append(row["id"])
    return examples.items()


def linguistic_review(folder, report, number, rows):
    """Match editorial decisions against the exact retained revision."""
    path = folder / f"review-{number:02}.tsv"
    decisions = {}
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t", strict=True)
            if reader.fieldnames != REVIEW_FIELDS:
                raise ValueError(f"Incorrect review columns in {path}")
            for item in reader:
                if (
                    None in item
                    or None in item.values()
                    or not item["id"].strip()
                    or item["id"] in decisions
                ):
                    raise ValueError(f"Malformed or duplicate review in {path}")
                decisions[item["id"]] = item

    pending = []
    for row in rows:
        item = decisions.get(row["id"])
        issues = []
        if not item:
            issues.append("missing review")
        elif any(item[k] != row[k] for k in REVIEW_CONTENT):
            issues.append("changed since review")
        else:
            editor, reviewer = (key(item[k]) for k in ("editor", "reviewer"))
            if not editor or not reviewer or editor == reviewer:
                issues.append("independent reviewer required")
            issues.extend(k for k in CHECKS if item[k] != "pass")
        if issues:
            pending.append([row["id"], " | ".join(issues)])

    save_table(report / f"pending-{number:02}.tsv", ["id", "issues"], pending)
    save_table(
        report / f"review-template-{number:02}.tsv",
        REVIEW_FIELDS,
        [[r[k] for k in REVIEW_CONTENT] + [""] * (len(CHECKS) + 2) for r in rows],
    )
    return len(pending)


def audit(
    folder, baseline_data, publish=False, *, batch=None, destination=FOUNDATION.parent
):
    missing, match, quality, fronts, backs = baseline_data
    queue = read_words(folder / "queue.txt")
    if len(queue) != len(missing) or set(queue) != missing:
        raise ValueError(
            "Queue and foundation gaps differ. Keep existing work and investigate."
        )
    count = batch_count(queue)
    if batch is not None and not 1 <= batch <= count:
        raise ValueError("Invalid batch number")
    rows = read_drafts(folder, batch or count)
    candidates = []
    audit_rows = []
    ready = []
    for i, (row, forms) in enumerate(
        zip(rows, match([r["front"] for r in rows]), strict=True)
    ):
        front = row["front"]
        hits = missing & forms
        issues = check(row, hits, fronts, backs)
        cost, warnings = quality.evaluate(
            front, set(English().split(front)), forms, hits, False
        )
        issues.extend(warnings)
        if not issues:
            ready.append(row)
            # Credit only the senses the reviewer explicitly verified.
            candidates.append(
                Candidate(i, tuple(sorted(set(row["targets"].split()))), cost)
            )
        audit_rows.append((row["id"], " ".join(sorted(hits)), " | ".join(issues)))
    selection = select(candidates)
    kept = [rows[i] for i in sorted(selection.kept)]
    report = folder / "reports"
    report.mkdir(exist_ok=True)
    save_table(
        report / "review.tsv",
        ["id", "automatic_matches", "issues", "decision", "essential_targets"],
        [
            (
                *record,
                "pending"
                if record[2]
                else "keep"
                if i in selection.kept
                else "overflow",
                " ".join(
                    w
                    for w in rows[i]["targets"].split()
                    if i in selection.kept and selection.retained[w] == 1
                ),
            )
            for i, record in enumerate(audit_rows)
        ],
    )
    full, selected = metrics(rows), metrics(kept)
    labels = (
        set(full)
        | {("grammar", t) for t in GRAMMAR}
        | {("contraction", t) for t in CORE}
    )
    save_table(
        report / "practice.tsv",
        ["category", "form", "draft", "selected"],
        [
            (group, name, full[group, name], selected[group, name])
            for group, name in sorted(labels)
        ],
    )
    errors = []
    practice = []
    grammar = []
    for number in range(1, count + 1):
        group = [r for r in kept if r["batch"] == number]
        if not group:
            continue
        pending = linguistic_review(folder, report, number, group)
        if pending:
            errors.append(f"Batch {number}: {pending} unresolved linguistic reviews")
        for tag in GRAMMAR:
            examples = [r for r in group if tag in r["grammar"].split()]
            distinct = len({key(r["front"]) for r in examples})
            grammar.append(
                [
                    number,
                    tag,
                    GRAMMAR_MINIMUM,
                    distinct,
                    " ".join(r["id"] for r in examples),
                ]
            )
            if distinct < GRAMMAR_MINIMUM:
                errors.append(f"Batch {number}: {tag} ({distinct}/{GRAMMAR_MINIMUM})")
        for form, meaning, minimum, ids in practice_rows(group):
            practice.append([number, form, meaning, minimum, len(ids), " ".join(ids)])
            if len(ids) < minimum:
                errors.append(
                    f"Batch {number}: {form} {meaning} ({len(ids)}/{minimum})"
                )
    save_table(
        report / "contractions.tsv",
        ["batch", "form", "meaning", "minimum", "selected", "ids"],
        practice,
    )
    save_table(
        report / "grammar.tsv", ["batch", "form", "minimum", "selected", "ids"], grammar
    )
    for field in ("front", "back"):
        if len({key(r[field]) for r in kept}) != len(kept):
            errors.append("duplicate selected " + field)
    # Allocate each stage from words not already certified by earlier drafts.
    remaining = list(queue)
    unassigned = list(queue)
    progress = []
    for number in range(1, count + 1):
        assigned = unassigned[:SIZE]
        earned = {
            w for r in ready if r["batch"] == number for w in r["targets"].split()
        }
        unassigned = [w for w in unassigned[SIZE:] if w not in earned]
        todo = [w for w in assigned if w not in earned]
        remaining = [w for w in remaining if w not in earned]
        for name, words in (("targets", assigned), ("todo", todo)):
            (report / f"batch-{number:02}-{name}.txt").write_text(
                "".join(w + "\n" for w in words), encoding="utf-8"
            )
        progress.append(
            [
                number,
                len(assigned),
                len(assigned) - len(todo),
                len(todo),
                len(remaining),
            ]
        )
    save_table(
        report / "progress.tsv",
        ["batch", "assigned", "verified", "todo", "remaining_after_batch"],
        progress,
    )
    if set(remaining) != missing - selection.retained.keys():
        raise ValueError("Selection lost coverage")
    (report / "remaining.txt").write_text(
        "".join(w + "\n" for w in remaining), encoding="utf-8"
    )
    mix = [selected["type", k] for k in KINDS]
    if batch is not None:
        if not progress[batch - 1][1] or any(row[3] for row in progress[:batch]):
            errors.append("Incomplete or empty batch")
        if len(kept) != len(rows):
            errors.append("Resolve overflow before publishing a batch")
    elif remaining:
        errors.append(f"{len(remaining)} missing targets")
    if len(rows) != len(ready):
        errors.append(f"{len(rows) - len(ready)} pending reviews")
    if max(mix) - min(mix) > 1:
        errors.append("check sentence balance")
    summary = {
        "candidates": len(rows),
        "selected": len(kept),
        "exact": selection.exact,
        "covered": 10000 - len(remaining),
        "mix": dict(zip(KINDS, mix)),
        "issues": errors,
    }
    (report / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    save_table(report / "selected.tsv", FIELDS, [[r[k] for k in FIELDS] for r in kept])
    save_table(
        report / "coverage.tsv",
        ["target", "verified_notes", "draft_ids"],
        [
            (w, selection.retained[w], " ".join(ids))
            for w, ids in coverage_rows(queue, kept)
        ],
    )

    if publish or batch is not None:
        if errors:
            raise ValueError("Resolve the reported issues before export")
        if batch is not None:
            append_batch(destination, kept, batch)
        else:
            with (folder / "advanced.tsv").open("xb") as out:
                out.write(import_file(kept))


def import_file(rows):
    out = io.StringIO()
    for header in read_words(FOUNDATION)[:6]:
        out.write(header.replace("#tags:foundation", "#tags:advanced") + "\n")
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    for row in rows:
        writer.writerow([html.escape(row[k], quote=False) for k in ("front", "back")])
    return out.getvalue().encode("utf-8")


def append_batch(destination, rows, number):
    batches = destination / "advanced-batches"
    batches.mkdir(parents=True, exist_ok=True)
    cumulative = destination / "advanced.tsv"
    for i in range(1, number):
        previous = batches / f"batch-{i:02}.tsv"
        if previous.read_bytes() != import_file(r for r in rows if r["batch"] == i):
            raise ValueError(f"Published batch {i} has changed")
    target = batches / f"batch-{number:02}.tsv"
    new = import_file(r for r in rows if r["batch"] == number)
    if target.exists() and target.read_bytes() != new:
        raise ValueError("This batch has already been published with different cards")
    combined = import_file(rows)
    previous = import_file(r for r in rows if r["batch"] < number)
    existing = cumulative.read_bytes() if cumulative.exists() else None
    if existing not in (combined, previous if number > 1 else None):
        raise ValueError("Cumulative import differs from the published batches")
    if not target.exists():
        with target.open("xb") as stream:
            stream.write(new)
    if existing != combined:
        temporary = cumulative.with_suffix(".tsv.tmp")
        with temporary.open("xb") as stream:
            stream.write(combined)
        temporary.replace(cumulative)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "audit", "export", "publish-batch"])
    parser.add_argument(
        "--folder", type=Path, default=ROOT / "vocabulary/aussie/advanced-draft"
    )
    parser.add_argument("--batch", type=int)
    args = parser.parse_args()
    if (args.command == "publish-batch") != (args.batch is not None):
        parser.error("Use --batch N with publish-batch only")
    data = baseline()
    if args.command == "init":
        initialise(args.folder, data[0])
    audit(args.folder, data, args.command == "export", batch=args.batch)


if __name__ == "__main__":
    main()
