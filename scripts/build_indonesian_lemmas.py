"""Build the Indonesian comparison lookup from MALINDO Morph's 2024 TSV."""

import gzip
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

WORD = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*\Z")
CLITICS = {"aku", "kamu", "dia", "engkau", "kami", "kita", "lah", "kah", "pun"}
# Verified meanings and standard spelling absent from the source dictionary.
LEMMA_OVERRIDES = {"menentang": "menentang", "mempengaruhi": "memengaruhi"}
FORM_OVERRIDES = {"ngak": "enggak", "kecil-kecil": "kecil"}
DISTINCT_REPETITIONS = {"ara-ara", "jalan-jalan", "kaki-kaki"}


def alternatives(value):
    result = set()
    for alternative in value.split("@"):
        parts = alternative.split("+")
        if len(parts) > 1:
            parts = [part for part in parts if part not in CLITICS]
        if len(parts) == 1 and WORD.fullmatch(parts[0]):
            result.add(parts[0])
    return result


def wiktionary(source):
    entries = defaultdict(list)
    with source.open(encoding="utf-8") as data:
        for line in data:
            entry = json.loads(line)
            entries[entry["word"].casefold()].append(entry)
    parts_of_speech = {
        word: {entry["pos"] for entry in senses} for word, senses in entries.items()
    }
    aliases = {}
    for word, definitions in entries.items():
        if len(word) < 2 or not WORD.fullmatch(word):
            continue
        senses = [sense for entry in definitions for sense in entry.get("senses", [])]
        if not senses or any("alt-of" not in sense.get("tags", []) for sense in senses):
            continue
        if any(
            "abbreviation" in sense.get("tags", [])
            and "contraction" not in sense.get("tags", [])
            for sense in senses
        ):
            continue
        targets = {
            item.get("word", "").casefold()
            for sense in senses
            for item in sense.get("alt_of", [])
        }
        if len(targets) != 1:
            continue
        target = next(iter(targets))
        if (
            target != word
            and WORD.fullmatch(target)
            and target in parts_of_speech
            and parts_of_speech[target] <= parts_of_speech[word]
        ):
            aliases[word] = target
    return parts_of_speech, aliases


def build(source, dictionary):
    parts_of_speech, aliases = wiktionary(dictionary)
    records = []
    for line in source.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) < 10:
            continue
        root, form, stem, lemma = (
            unicodedata.normalize("NFC", fields[i]).casefold() for i in (1, 2, 8, 9)
        )
        choices = alternatives(lemma)
        if choices and WORD.fullmatch(form) and "-kah" not in fields[4]:
            # Some dictionary rows incorrectly attach an extra suffix to a passive.
            if (
                fields[3:7] == ["di-", "0", "0", "0"]
                and form == "di" + root
                and stem != root
            ):
                stem, choices = root, {root}
            records.append(
                (
                    fields[0][:2],
                    form,
                    stem,
                    choices,
                    fields[3] == "0"
                    and fields[5:7] == ["0", "0"]
                    and fields[4] in {"0", "-kan", "-i"},
                )
            )

    checked_forms = {form for rank, form, _, _, _ in records if rank in {"cc", "ec"}}
    ambiguous_bases = {
        form
        for rank, form, stem, choices, uninflected in records
        if rank == "cc"
        and uninflected
        and form == stem
        and len(choices) > 1
        and form in choices
    }
    candidates = defaultdict(list)
    for rank, form, stem, choices, uninflected in records:
        if (
            rank in {"cc", "ec"}
            and uninflected
            and form == stem
            and form not in ambiguous_bases
        ):
            for lemma in choices:
                candidates[lemma].append((rank, form))
    bases = {}
    for lemma, candidates_for_lemma in candidates.items():
        rank = min(rank for rank, _ in candidates_for_lemma)
        forms = {
            form for entry_rank, form in candidates_for_lemma if entry_rank == rank
        }
        if len(forms) == 1:
            form = next(iter(forms))
            if not (
                lemma.startswith("me")
                and form in parts_of_speech
                and "verb" not in parts_of_speech[form]
            ):
                bases[lemma] = form
    bases.update(LEMMA_OVERRIDES)

    entries = defaultdict(list)
    for rank, form, stem, choices, _ in records:
        # A word that is itself one of several stems can have a separate meaning.
        stems = alternatives(stem)
        ambiguous = len(stems) > 1 and form in stems
        entries[form].append(
            ({"cc": 0, "ec": 1, "ex": 2}.get(rank, 3), choices, ambiguous, stem == form)
        )

    mapping = {}
    for form, rows in entries.items():
        if form in DISTINCT_REPETITIONS:
            continue
        rank = min(row[0] for row in rows)
        rows = [row for row in rows if row[0] == rank]
        choices = {
            bases.get(lemma, lemma) for _, lemmas, _, _ in rows for lemma in lemmas
        }
        parts = form.split("-")
        if len(parts) == 2 and parts[0] == parts[1] and choices == {form, parts[0]}:
            if any({form, parts[0]} <= row[1] for row in rows):
                mapping[form] = parts[0]
        elif any(row[2] or row[3] for row in rows):
            continue
        elif form not in choices and len(choices) == 1:
            mapping[form] = next(iter(choices))

    for word, target in aliases.items():
        lexical_repetition = "-" in word and any(
            rank <= 1 and choices == {word}
            for rank, choices, _, _ in entries.get(word, [])
        )
        if (
            word not in mapping
            and word not in DISTINCT_REPETITIONS
            and not lexical_repetition
        ):
            mapping[word] = target
    mapping.update(FORM_OVERRIDES)

    def terminal(word):
        visited = set()
        while word in mapping and word not in visited:
            visited.add(word)
            word = mapping[word]
        return word if word not in visited else None

    return {
        word: result
        for word in sorted(mapping)
        if (result := terminal(word)) is not None
        and result != word
        and result in checked_forms
    }


if __name__ == "__main__":
    source, dictionary, destination = map(Path, sys.argv[1:])
    data = "".join(
        f"{word}\t{base}\n" for word, base in build(source, dictionary).items()
    )
    destination.write_bytes(gzip.compress(data.encode("utf-8"), mtime=0))
