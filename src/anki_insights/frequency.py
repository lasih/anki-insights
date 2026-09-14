"""Additive tags for sentences containing no eligible frequent vocabulary."""

import csv
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .anki import AnkiClient, deck_query
from .inventory import Inventory, compare_inventories, load_inventory
from .iterables import batches
from .normalization import Lexeme, LexicalNormalizer, learning_text, word_form
from .notes import AnkiNote, required_field_value
from .paths import ANKI_URL, output_directory
from .prune import WordFlagResult
from .storage import atomic_text
from .tokenization import tokenized_notes
from .tokenizers import Tokenizer, build_tokenizer, language_code
from .vocabulary import load_words, vocabulary_path

# Deliberately small: connectors, prepositions, demonstratives and particles.
# Pronouns, negation, auxiliaries and content words remain learning targets.
INDONESIAN_IGNORED_WORDS = frozenset(
    "ke ya ini itu yang dan di untuk dari dengan pada dalam oleh atau "
    "serta tetapi tapi karena sebagai bahwa pun lah kah dong sih deh kok nih tuh".split()
)


def no_frequency_found(
    notes: Iterable[AnkiNote],
    frequent_words: Iterable[str],
    tokenizer: Tokenizer,
    front_field: str = "Front",
    *,
    language: str,
    ignore_words: Iterable[str] = (),
    use_default_ignores: bool = True,
) -> list[int]:
    """Select notes with zero matches, using the same tokenization as default dedup.

    Frequency entries and ignores pass through the same tokenizer as sentences.
    Each note is independent. Empty sentences match nothing; missing fields fail.
    """
    code = language_code(language)
    if not front_field.strip():
        raise ValueError("front_field must not be empty")

    def tokens(entries: Iterable[str]) -> set[str]:
        synthetic: Iterable[AnkiNote] = (
            {"noteId": i, "fields": {"Front": {"value": entry}}}
            for i, entry in enumerate(entries)
        )
        result: set[str] = set()
        for _, _, words in tokenized_notes(synthetic, tokenizer):
            result.update(words)
        return result

    frequent = tokens(frequent_words)
    if not frequent:
        raise ValueError("Frequency list contains no usable tokens")
    ignored = tokens(ignore_words)
    if code == "id" and use_default_ignores:
        ignored.update(tokens(sorted(INDONESIAN_IGNORED_WORDS)))
    eligible = frequent - ignored

    def validated_notes() -> Iterable[AnkiNote]:
        for note in notes:
            required_field_value(note, front_field)
            yield note

    return [
        note_id
        for note_id, _, words in tokenized_notes(
            validated_notes(), tokenizer, front_field
        )
        if words.isdisjoint(eligible)
    ]


def run_frequency_flag(
    deck: str,
    language: str,
    *,
    front_field: str = "Front",
    output_dir: str | Path | None = None,
    ignore_words: Iterable[str] = (),
    use_default_ignores: bool = True,
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    client: AnkiClient | None = None,
) -> WordFlagResult:
    """Load the language's frequent_words inventory and tag unmatched notes."""
    frequent = load_words(vocabulary_path(output_dir, language, "frequent"))
    if not frequent:
        raise ValueError("Frequency list is empty")
    if not front_field.strip():
        raise ValueError("front_field must not be empty")
    tokenizer = build_tokenizer(language)
    client = client if client is not None else AnkiClient(anki_url)
    ids = client.find_notes(deck_query(deck))
    selected = no_frequency_found(
        client.iter_notes(ids),
        frequent,
        tokenizer,
        front_field,
        language=language,
        ignore_words=ignore_words,
        use_default_ignores=use_default_ignores,
    )
    result = WordFlagResult("no_frequency_found", selected, len(ids))
    if not dry_run and result.note_ids:
        client.add_tags(result.note_ids, result.tag)
    return result


@dataclass(frozen=True)
class FrequencySelection:
    keep_ids: list[int]
    redundant_ids: list[int]
    covered_words: set[str]
    covered_words_before: set[str]
    total_frequent_words: int
    rows: list[dict[str, str | int]]


def select_frequency_sentences(
    notes: Iterable[AnkiNote],
    frequent: Inventory,
    normalizer: LexicalNormalizer,
    *,
    front_field: str = "Front",
    ignore_words: Iterable[str] = (),
    use_default_ignores: bool = True,
) -> FrequencySelection:
    """Select sentences using inventory exact/lemma rules, then remove redundancy.

    Prioritize non-ignored entries, then preserve any remaining full-list coverage.
    Every final keeper uniquely covers at least one frequency entry.
    Preserves all covered entries, but does not promise a globally smallest
    subset. Root-family similarity never counts as coverage.
    """
    if frequent.profile != normalizer.profile:
        raise ValueError(
            "Normalization profiles differ; regenerate the frequency inventory"
        )
    if not front_field.strip():
        raise ValueError("front_field must not be empty")
    if not frequent.words:
        raise ValueError("Frequency list is empty")
    ignored = {word_form(word) for word in ignore_words}
    if frequent.profile["language"] == "id" and use_default_ignores:
        ignored.update(INDONESIAN_IGNORED_WORDS)
    eligible = set(frequent.words) - ignored
    lemma_targets: dict[str, set[str]] = defaultdict(set)
    for word in frequent.lexemes:
        lemma_targets[word.lemma].add(word.form)
    seen: set[str] = set()
    rows: list[dict[str, str | int]] = []
    matches: list[set[str]] = []
    evidence: list[set[Lexeme]] = []
    all_targets = set(frequent.words)
    kept_indices: list[int] = []
    for batch in batches(notes, 256):
        texts = [required_field_value(note, front_field) for note in batch]
        for note, text, words in zip(
            batch, texts, normalizer.analyze_many(texts), strict=True
        ):
            evidence.append(set(words))
            matched = {word.form for word in words} & all_targets
            for word in words:
                matched.update(lemma_targets.get(word.lemma, ()))
            matches.append(matched)
            added = (matched & eligible) - seen
            if added:
                kept_indices.append(len(rows))
                seen.update(added)
                status = "KEEP"
            else:
                status = "FREQUENCY_DUPLICATE" if matched else "NO_FREQUENCY_FOUND"
            rows.append(
                {
                    "note_id": note["noteId"],
                    "status": status,
                    "text": learning_text(text),
                    "matched_frequent_words": " | ".join(sorted(matched)),
                    "new_frequent_words": " | ".join(sorted(added)),
                }
            )
    # Ignored particles must not silently lower full-file coverage. Restore
    # representatives for any entries the preferred selection leaves uncovered.
    selected_coverage: set[str] = set().union(*(matches[i] for i in kept_indices))
    selected_indices = set(kept_indices)
    for index, matched in enumerate(matches):
        if index not in selected_indices and matched - selected_coverage:
            kept_indices.append(index)
            rows[index]["status"] = "KEEP"
            selected_coverage.update(matched)
    kept_indices.sort()
    # A later keeper can make an earlier one unnecessary (e.g. "apple", then
    # "apple pear"). Remove such notes without losing a single covered entry.
    counts = Counter(word for index in kept_indices for word in matches[index])
    retained = set(kept_indices)
    for index in reversed(kept_indices):
        if all(counts[word] > 1 for word in matches[index]):
            retained.remove(index)
            counts.subtract(matches[index])
            rows[index]["status"] = "FREQUENCY_DUPLICATE"

    expected_coverage = set().union(*matches)
    covered_after: set[str] = set()
    keep: list[int] = []
    redundant: list[int] = []
    for index, row in enumerate(rows):
        row["new_frequent_words"] = ""
        row["essential_frequent_words"] = ""
        if index in retained:
            keep.append(int(row["note_id"]))
            row["new_frequent_words"] = " | ".join(
                sorted(matches[index] - covered_after)
            )
            row["essential_frequent_words"] = " | ".join(
                sorted(word for word in matches[index] if counts[word] == 1)
            )
            covered_after.update(matches[index])
        else:
            redundant.append(int(row["note_id"]))

    # Rebuild both inventories from sentence evidence and use the existing
    # coverage implementation as an independent check of the selector's matches.
    def inventory_coverage(indices: Iterable[int]) -> set[str]:
        lexemes: set[Lexeme] = set()
        for index in indices:
            lexemes.update(evidence[index])
        inventory = Inventory(
            sorted({word.form for word in lexemes}), sorted(lexemes), normalizer.profile
        )
        return {
            row.word
            for row in compare_inventories(inventory, frequent).matches
            if row.status in {"exact", "lemma"}
        }

    verified_before = inventory_coverage(range(len(rows)))
    verified_after = inventory_coverage(sorted(retained))
    lost = verified_before - verified_after
    if lost:
        raise ValueError(
            "Frequency selection lost coverage; no tags were written. Lost entries: "
            + ", ".join(sorted(lost))
        )
    if (
        verified_before != verified_after
        or verified_before != expected_coverage
        or verified_after != covered_after
    ):
        raise ValueError(
            "Frequency selection coverage verification failed; no tags were written"
        )
    return FrequencySelection(
        keep, redundant, verified_after, verified_before, len(frequent.words), rows
    )


def run_frequency_selection(
    deck: str,
    language: str,
    *,
    front_field: str = "Front",
    output_dir: str | Path | None = None,
    report_path: str | Path | None = None,
    ignore_words: Iterable[str] = (),
    use_default_ignores: bool = True,
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    client: AnkiClient | None = None,
) -> FrequencySelection:
    """Report a coverage-preserving subset and refresh frequency_duplicate tags."""
    code = language_code(language)
    frequent = load_inventory(vocabulary_path(output_dir, code, "frequent"), code)
    normalizer = LexicalNormalizer(code)
    if frequent.profile != normalizer.profile:
        raise ValueError(
            "Normalization profiles differ; regenerate the frequency inventory"
        )
    if not front_field.strip() or not frequent.words:
        raise ValueError("Sentence field and frequency inventory must not be empty")
    client = client if client is not None else AnkiClient(anki_url)
    ids = client.find_notes(deck_query(deck))
    result = select_frequency_sentences(
        client.iter_notes(ids),
        frequent,
        normalizer,
        front_field=front_field,
        ignore_words=ignore_words,
        use_default_ignores=use_default_ignores,
    )
    report = (
        Path(report_path)
        if report_path is not None
        else (output_directory(code, "reports") / "frequency_selection.csv")
    )
    with atomic_text(report) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "note_id",
                "status",
                "text",
                "matched_frequent_words",
                "new_frequent_words",
                "essential_frequent_words",
            ],
        )
        writer.writeheader()
        writer.writerows(result.rows)
    if not dry_run:
        client.remove_tags(ids, "frequency_duplicate")
        client.add_tags(result.redundant_ids, "frequency_duplicate")
    return result
