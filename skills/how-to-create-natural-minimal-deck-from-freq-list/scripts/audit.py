"""Offline Anki Insights selection and provisional sentence counts for a draft."""

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path
from unicodedata import normalize

from anki_insights.config import load_workflow, resolve_lists
from anki_insights.frequency.plan import FrequencyPlan
from anki_insights.languages.base import written_words
from anki_insights.languages.english_practice import (
    CONTRACTIONS,
    CORE,
    PRACTICE_MINIMUM,
    SENSES,
)
from anki_insights.text import front_text
from anki_insights.workflows import compare

NEGATIVE = {
    "en": r"n't\b|\b(?:never|not|no|neither|nor|nobody|none|nowhere|nothing|cannot)\b",
    "es": r"\b(?:no|ni|nunca|jamás|nadie|nada|ningún|ningun[oa]s?|tampoco)\b",
    "id": r"\b(?:tidak|tak|bukan|belum|jangan|nggak|enggak|gak|ga|ngga|tanpa)\b",
}
FORMS = {
    "en": " ".join(CONTRACTIONS) + " never neither nobody",
    "es": """no ni nunca jamás nadie nada ningún tampoco hay había habían hubiera
             hubieras hubieran habría he has han estoy está están voy vamos podemos
             podría puedes que qué sí si tú usted ustedes se le les lo la al del""",
    "id": """saya aku kamu kita kami tidak tak bukan belum jangan nggak enggak sudah
             masih sedang lagi baru pernah akan bisa harus mau kalau karena apa
             apakah kapan bagaimana kenapa siapa mana kan tolong boleh""",
}


def key(text):
    return normalize("NFC", text).replace("’", "'").casefold()


def form_counts(path, language, notes, fronts, kept):
    full, selected = Counter(), Counter()
    examples = []
    for note, front in zip(notes, fronts, strict=True):
        tokens = set(written_words(key(front)))
        full.update(tokens)
        if note["noteId"] in kept:
            selected.update(tokens)
            if language == "en":
                for token in sorted(tokens.intersection(CORE)):
                    examples.append(
                        [
                            token,
                            note["noteId"],
                            front,
                            " / ".join(SENSES.get(token, ())),
                        ]
                    )
    if language == "en":
        with path.with_name("form-examples.tsv").open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.writer(stream, delimiter="\t")
            writer.writerow(["form", "note_id", "front", "expand_in_context"])
            writer.writerows(sorted(examples))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["form", "full", "selected", "practice_minimum", "short_by"])
        for form in FORMS[language].split():
            minimum = PRACTICE_MINIMUM if language == "en" and key(form) in CORE else 0
            writer.writerow(
                [
                    form,
                    full[key(form)],
                    selected[key(form)],
                    minimum,
                    max(0, minimum - selected[key(form)]),
                ]
            )


def validate_snapshot(notes, cards, deck):
    if not notes or len({n["noteId"] for n in notes}) != len(notes):
        raise ValueError("Expected a nonempty draft with unique note IDs")
    owners = [(cid, n["noteId"]) for n in notes for cid in n["cards"]]
    actual = [(c["cardId"], c["note"]) for c in cards]
    if len(dict(actual)) != len(cards) or sorted(owners) != sorted(actual):
        raise ValueError("Card IDs and owners must match the note snapshot exactly")
    if any(c["deckName"] != deck.name for c in cards):
        raise ValueError(f"Every card must belong to the exact deck {deck.name!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("code", help="Workflow deck code with profile en, es or id")
    parser.add_argument("notes", type=Path, help="notesInfo result array")
    parser.add_argument("cards", type=Path, help="cardsInfo result array")
    parser.add_argument("output", type=Path, help="New report directory")
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    workflow = load_workflow(args.config)
    deck = workflow.decks[args.code]
    if deck.language not in NEGATIVE:
        parser.error("Choose a deck using en, es or id")
    notes = json.loads(args.notes.read_text(encoding="utf-8"))
    cards = json.loads(args.cards.read_text(encoding="utf-8"))
    validate_snapshot(notes, cards, deck)
    lists, _ = resolve_lists(workflow, [args.code], {}, True, None)
    targets = compare(lists[args.code], deck.language)
    plan = FrequencyPlan(
        deck.language,
        deck.rules,
        targets,
        workflow.frequency_selection,
        deck.priority_tags,
    )
    fronts, backs = [
        [front_text(n["fields"][field]["value"]) for n in notes]
        for field in ("Front", "Back")
    ]
    reviewed = {c["cardId"] for c in cards if c["reps"] > 0}
    plan.collect(notes, fronts, deck.rules.words_many(fronts), reviewed)
    covered = plan.finish()
    missing = [
        w
        for w in (targets if isinstance(targets, list) else sorted(targets))
        if w not in covered
    ]

    args.output.mkdir(parents=True, exist_ok=False)
    plan.write(args.output / "plan.jsonl")
    form_counts(
        args.output / "forms.tsv", deck.language, notes, fronts, plan.selection.kept
    )
    (args.output / "missing.txt").write_text(
        "".join(w + "\n" for w in missing), encoding="utf-8"
    )
    totals = {"full": Counter(), "selected": Counter()}
    counts = [Counter(map(key, side)) for side in (fronts, backs)]
    with (args.output / "audit.tsv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(
            [
                "note_id",
                "selected",
                "front",
                "back",
                "type_guess",
                "negative_question_guess",
                "depends_on_note",
                "check",
            ]
        )
        rows = plan.rows()
        next(rows)  # Plan summary
        for row, front, back in zip(rows, fronts, backs, strict=True):
            flags = []
            for name, value, count in zip(
                ("front", "back"), (front, back), counts, strict=True
            ):
                if not value:
                    flags.append(f"empty {name}")
                if value.endswith("."):
                    flags.append(f"final dot on {name}")
                if count[key(value)] > 1:
                    flags.append(f"repeated {name}")
            if front.endswith("?") != back.endswith("?"):
                flags.append("question mismatch")
            negative = bool(re.search(NEGATIVE[deck.language], key(front)))
            question = front.endswith("?")
            if (
                deck.language == "id"
                and question
                and re.search(r"\b(sudah|udah)\b.*\bbelum\?$", key(front))
            ):
                negative = False
                flags.append("check alternative question")
            kind = "question" if question else "negative" if negative else "affirmative"
            for group, counter in totals.items():
                if group == "full" or row["selected"]:
                    counter[kind] += 1
                    counter["negative_questions"] += int(question and negative)
            writer.writerow(
                [
                    row["note_id"],
                    row["selected"],
                    front,
                    back,
                    kind,
                    question and negative,
                    " ".join(row["depends_on_note"]),
                    " | ".join(flags + list(row["review"])),
                ]
            )
    print(
        json.dumps(
            {
                "plan": plan.summary,
                "missing": len(missing),
                "provisional_counts": totals,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
