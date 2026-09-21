"""Case-insensitive whole-word frequency coverage and duplicate tagging."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from .anki import AnkiClient, deck_query
from .languages import language_code
from .notes import AnkiNote
from .paths import ANKI_URL, output_directory
from .prune import WordFlagResult
from .storage import load_words, save_csv
from .tokenization import surface_tokens, tokenized_notes
from .tokenizers import Tokenizer, build_tokenizer
from .vocabulary import vocabulary_path


def _frequent_tokens(entries: Iterable[str], tokenizer: Tokenizer) -> set[str]:
    words: set[str] = set()
    for _, tokens in surface_tokens(entries, tokenizer):
        words.update(tokens)
    if not words:
        raise ValueError("Frequency list contains no usable tokens")
    return words


def no_frequency_found(
    notes: Iterable[AnkiNote],
    frequent_words: Iterable[str],
    tokenizer: Tokenizer,
    front_field: str = "Front",
) -> list[int]:
    """Return notes containing none of the case-insensitive frequency words."""
    frequent = _frequent_tokens(frequent_words, tokenizer)
    return [
        note_id
        for note_id, _, words in tokenized_notes(notes, tokenizer, front_field)
        if words.isdisjoint(frequent)
    ]


def run_frequency_flag(
    deck: str,
    language: str,
    *,
    front_field: str = "Front",
    output_dir: str | Path | None = None,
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
    )
    result = WordFlagResult("no_frequency_found", selected, len(ids))
    if not dry_run:
        selected_ids = set(selected)
        client.add_tags(result.note_ids, result.tag)
        client.remove_tags(
            [note_id for note_id in ids if note_id not in selected_ids], result.tag
        )
    return result


class FrequencyReportRow(TypedDict):
    note_id: int
    status: str
    text: str
    matched_frequent_words: str
    new_frequent_words: str
    essential_frequent_words: str


@dataclass(frozen=True)
class FrequencySelection:
    keep_ids: list[int]
    redundant_ids: list[int]
    covered_words: set[str]
    covered_words_before: set[str]
    total_frequent_words: int
    rows: list[FrequencyReportRow]


def _frequency_keepers(matches: list[set[str]]) -> tuple[set[int], Counter[str]]:
    kept: set[int] = set()
    covered: set[str] = set()
    for index, matched in enumerate(matches):
        if matched - covered:
            kept.add(index)
            covered.update(matched)
    counts = Counter(word for index in kept for word in matches[index])
    # A later sentence can make an earlier keeper redundant.
    for index in sorted(kept, reverse=True):
        if all(counts[word] > 1 for word in matches[index]):
            kept.remove(index)
            counts.subtract(matches[index])
    return kept, counts


def select_frequency_sentences(
    notes: Iterable[AnkiNote],
    frequent: Iterable[str],
    tokenizer: Tokenizer,
    *,
    front_field: str = "Front",
) -> FrequencySelection:
    """Keep a coverage-preserving subset of sentences using exact word forms.

    Each final keeper supplies a frequency word absent from all other keepers.
    This greedy selection does not promise a globally smallest subset.
    """
    all_targets = _frequent_tokens(frequent, tokenizer)
    sentences = list(tokenized_notes(notes, tokenizer, front_field))
    matches = [words & all_targets for _, _, words in sentences]
    retained, counts = _frequency_keepers(matches)

    expected_coverage = set().union(*matches)
    covered_after: set[str] = set()
    keep: list[int] = []
    redundant: list[int] = []
    rows: list[FrequencyReportRow] = []
    for index, ((note_id, text, _), matched) in enumerate(
        zip(sentences, matches, strict=True)
    ):
        added: set[str] = set()
        essential: set[str] = set()
        if index in retained:
            keep.append(note_id)
            status = "KEEP"
            added = matched - covered_after
            essential = {word for word in matched if counts[word] == 1}
            covered_after.update(matched)
        else:
            redundant.append(note_id)
            status = "FREQUENCY_DUPLICATE" if matched else "NO_FREQUENCY_FOUND"
        rows.append(
            {
                "note_id": note_id,
                "status": status,
                "text": text,
                "matched_frequent_words": " | ".join(sorted(matched)),
                "new_frequent_words": " | ".join(sorted(added)),
                "essential_frequent_words": " | ".join(sorted(essential)),
            }
        )

    verified_before = set().union(*(words for _, _, words in sentences)) & all_targets
    verified_after = (
        set().union(*(sentences[index][2] for index in retained)) & all_targets
    )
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
        keep, redundant, verified_after, verified_before, len(all_targets), rows
    )


def run_frequency_selection(
    deck: str,
    language: str,
    *,
    front_field: str = "Front",
    output_dir: str | Path | None = None,
    report_path: str | Path | None = None,
    anki_url: str = ANKI_URL,
    dry_run: bool = False,
    client: AnkiClient | None = None,
) -> FrequencySelection:
    """Report a coverage-preserving subset and refresh frequency_duplicate tags."""
    code = language_code(language)
    frequent = load_words(vocabulary_path(output_dir, code, "frequent"))
    tokenizer = build_tokenizer(code)
    if not front_field.strip() or not frequent:
        raise ValueError("Sentence field and frequency inventory must not be empty")
    client = client if client is not None else AnkiClient(anki_url)
    ids = client.find_notes(deck_query(deck))
    result = select_frequency_sentences(
        client.iter_notes(ids),
        frequent,
        tokenizer,
        front_field=front_field,
    )
    report = (
        Path(report_path)
        if report_path is not None
        else (output_directory(code, "reports") / "frequency_selection.csv")
    )
    save_csv(result.rows, report, list(FrequencyReportRow.__annotations__))
    if not dry_run:
        client.remove_tags(result.keep_ids, "frequency_duplicate")
        client.add_tags(result.redundant_ids, "frequency_duplicate")
    return result
