from pathlib import Path

from . import anki
from .pinyin import PinyinConverter
from .text import cloze_text, visible_text
from .tokenizers import words, words_many

TAG = "!DUPLICATED"
LANGUAGES = ("en", "id", "zh")


def tokens(text, language):
    return words(cloze_text(visible_text(text)), language)


def write_words(path, values):
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{word}\n" for word in sorted(values)), encoding="utf-8")


def compare(path, language):
    text = Path(path).expanduser().read_text(encoding="utf-8-sig")
    return tokens(text, language)


def check_input_paths(sources, output):
    output = Path(output).expanduser().resolve()
    destinations = {
        (output / f"{language}_{kind}.txt").resolve()
        for language in LANGUAGES
        for kind in ("words", "missing")
    }
    for source in sources:
        if not source:
            continue
        source = Path(source).expanduser().resolve()
        if source in destinations or (
            source.exists()
            and any(dest.exists() and source.samefile(dest) for dest in destinations)
        ):
            raise ValueError(
                f"Word list would be overwritten by an output file: {source}"
            )


def process(deck, language, output, dry_run=False, compare_file=None):
    check_input_paths([compare_file], output)
    notes = anki.notes_in_deck(deck)
    if not notes:
        raise ValueError(f"No notes found in deck {deck!r}.")
    for note in notes:
        needed = {"Front", "Back"} | ({"Pinyin"} if language == "zh" else set())
        if not needed <= note["fields"].keys():
            raise ValueError(
                f"Note {note['noteId']} in {deck} is missing fields: {', '.join(sorted(needed - note['fields'].keys()))}"
            )
    missing = compare(compare_file, language) if compare_file else None
    converter = PinyinConverter() if language == "zh" else None
    seen, add, remove, updates, problems = set(), [], [], [], []
    pinyin_ready = 0
    notes.sort(key=lambda n: n["noteId"])
    fronts = (
        cloze_text(visible_text(note["fields"]["Front"]["value"])) for note in notes
    )
    for note, current in zip(notes, words_many(fronts, language), strict=True):
        note_id = note["noteId"]
        front = note["fields"]["Front"]["value"]
        if not current:
            problems.append(
                f"{note_id}: Front has no words; duplicate tag left unchanged"
            )
        else:
            duplicate = not bool(current - seen)
            tagged = TAG in note["tags"]
            if duplicate and not tagged:
                add.append(note_id)
            elif tagged and not duplicate:
                remove.append(note_id)
            seen.update(current)
        if converter:
            try:
                value = converter.convert(front)
                if not value:
                    problems.append(f"{note_id}: no pinyin generated")
            except ValueError as exc:
                problems.append(f"{note_id}: {exc}")
                value = ""
            pinyin_ready += bool(value)
            if value != note["fields"]["Pinyin"]["value"]:
                updates.append((note_id, value))
    output = Path(output).expanduser()
    if not dry_run:
        for group in anki.batches(add):
            anki.call("addTags", notes=group, tags=TAG)
        for group in anki.batches(remove):
            anki.call("removeTags", notes=group, tags=TAG)
        for note_id, value in updates:
            anki.call(
                "updateNoteFields", note={"id": note_id, "fields": {"Pinyin": value}}
            )
        write_words(output / f"{language}_words.txt", seen)
        if missing is not None:
            write_words(output / f"{language}_missing.txt", missing - seen)
    return {
        "notes": len(notes),
        "words": len(seen),
        "duplicates": sum(TAG in note["tags"] for note in notes)
        + len(add)
        - len(remove),
        "tagged": len(add),
        "untagged": len(remove),
        "pinyin": len(updates),
        "pinyin_ready": pinyin_ready,
        "missing": len(missing - seen) if missing is not None else None,
        "problems": problems,
    }
