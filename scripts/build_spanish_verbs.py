"""Build the Spanish comparison lookup from two gzipped Wiktextract JSONL files."""

import gzip
import json
import sys
from pathlib import Path


def verb_forms(path, headwords):
    """Keep verb forms with one infinitive and no competing lexical reading."""
    forms = {}
    rejected = set()
    with gzip.open(path, "rt", encoding="utf-8") as source:
        for line in source:
            entry = json.loads(line)
            word = entry.get("word", "")
            if (
                entry.get("lang_code") != "es"
                or not word.isalpha()
                or not word.islower()
                or word in headwords
            ):
                continue
            if entry.get("pos") != "verb":
                rejected.add(word)
                continue
            for sense in entry.get("senses", []):
                bases = {item["word"] for item in sense.get("form_of", [])}
                # Some Spanish entries list both tener and tenerse.
                bases = {
                    base
                    for base in bases
                    if not (base.endswith("se") and base[:-2] in bases)
                }
                if len(bases) != 1:
                    rejected.add(word)
                    continue
                base = bases.pop()
                if (
                    base not in headwords
                    or not base.endswith(("ar", "er", "ir"))
                    or forms.setdefault(word, base) != base
                ):
                    rejected.add(word)
    return {
        word: base for word, base in forms.items() if word not in rejected
    }, rejected


def build(english, spanish, word_list):
    headwords = set(word_list.read_text(encoding="utf-8").splitlines())
    en, _ = verb_forms(english, headwords)
    es, rejected = verb_forms(spanish, headwords)
    # The Spanish extract often omits infinitives with attached pronouns.
    pronouns = {"me", "te", "se", "nos", "os", "lo", "la", "los", "las", "le", "les"}
    for form, base in sorted(en.items()):
        if es.get(form) == base or (
            form not in es
            and form not in rejected
            and form.startswith(base)
            and form[len(base) :] in pronouns
        ):
            yield f"{form}\t{base}\n"


if __name__ == "__main__":
    english, spanish, word_list, destination = map(Path, sys.argv[1:])
    data = "".join(build(english, spanish, word_list))
    destination.write_bytes(gzip.compress(data.encode("utf-8"), mtime=0))
