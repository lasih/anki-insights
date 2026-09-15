"""Persist normalization evidence and compare inventories without loading NLP."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Literal

from .iterables import batches, validate_limit
from .normalization import NORMALIZATION_STRATEGY, Lexeme, LexicalNormalizer
from .storage import atomic_text, save_csv, word_lines


@dataclass(frozen=True)
class Inventory:
    words: list[str]
    lexemes: list[Lexeme]
    profile: dict[str, str]
    total: int = 0
    empty: int = 0


def collect_inventory(
    texts: Iterable[str], normalizer: LexicalNormalizer, *, limit: int | None = None
) -> Inventory:
    validate_limit(limit)
    forms: dict[str, None] = {}
    lexemes: set[Lexeme] = set()
    total = empty = 0
    for batch in batches(texts, 1 if limit else 256):
        for _, analyzed in zip(batch, normalizer.analyze_many(batch), strict=True):
            total += 1
            empty += not analyzed
            for word in analyzed:
                if limit is None or word.form in forms or len(forms) < limit:
                    forms[word.form] = None
                    lexemes.add(word)
            if limit is not None and len(forms) >= limit:
                return Inventory(
                    list(forms), sorted(lexemes), dict(normalizer.profile), total, empty
                )
    return Inventory(
        list(forms), sorted(lexemes), dict(normalizer.profile), total, empty
    )


def analysis_path(path: Path) -> Path:
    return path.with_suffix(".analysis.json")


def save_inventory(
    inventory: Inventory, path: Path, *, sort_words: bool = False
) -> None:
    words = sorted(inventory.words) if sort_words else inventory.words
    contents = "".join(word_lines(words))
    evidence = {
        "schema": 1,
        "profile": inventory.profile,
        "words_sha256": hashlib.sha256(contents.encode("utf-8")).hexdigest(),
        "lexemes": [word.to_dict() for word in inventory.lexemes],
    }
    # Invalidate old evidence first, even if the forms stay identical while
    # their context/lemmas change. Evidence is committed last.
    analysis_path(path).unlink(missing_ok=True)
    with atomic_text(path) as handle:
        handle.write(contents)
    with atomic_text(analysis_path(path)) as handle:
        json.dump(evidence, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def load_inventory(path: Path, language: str) -> Inventory:
    try:
        evidence = json.loads(analysis_path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(
            f"Missing lemma analysis for {path}; regenerate with --normalization lemma"
        ) from exc
    contents = path.read_bytes()
    if not isinstance(evidence, dict) or evidence.get("schema") != 1:
        raise ValueError(f"Invalid inventory analysis: {analysis_path(path)}")
    profile = evidence.get("profile")
    if not isinstance(profile, dict) or profile.get("language") != language:
        raise ValueError(f"Inventory language mismatch: {path}")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in profile.items()):
        raise ValueError(f"Invalid normalization profile: {path}")
    strategy = profile.get("strategy", "")
    if (
        strategy.startswith("conservative-lemma-")
        and strategy != NORMALIZATION_STRATEGY
    ):
        raise ValueError(
            f"Outdated normalization analysis for {path}; regenerate both inventories "
            "with --normalization lemma"
        )
    if hashlib.sha256(contents).hexdigest() != evidence.get("words_sha256"):
        raise ValueError(
            f"Stale lemma analysis for {path}; regenerate with --normalization lemma"
        )
    words = contents.decode("utf-8").splitlines()
    records = evidence.get("lexemes")
    if not isinstance(records, list):
        raise ValueError(f"Invalid normalization records: {path}")
    lexemes: list[Lexeme] = []
    for record in records:
        if not isinstance(record, dict) or set(record) != {
            "form",
            "lemma",
            "root",
            "grammar",
        }:
            raise ValueError(f"Invalid normalization record: {path}")
        if not all(isinstance(value, str) for value in record.values()) or not all(
            record[key] for key in ("form", "lemma", "root")
        ):
            raise ValueError(f"Invalid normalization record: {path}")
        lexemes.append(Lexeme(**record))
    if set(words) != {word.form for word in lexemes}:
        raise ValueError(f"Incomplete normalization evidence: {path}")
    return Inventory(words, lexemes, profile)


@dataclass(frozen=True)
class Match:
    rank: int
    word: str
    lemmas: str
    roots: str
    status: Literal["exact", "lemma", "related", "missing"]
    matched_forms: str


@dataclass(frozen=True)
class LexicalCoverage:
    matches: list[Match]
    missing_lemmas: list[str]

    @property
    def covered_words(self) -> int:
        return sum(row.status in {"exact", "lemma"} for row in self.matches)

    @property
    def missing_words(self) -> list[str]:
        return [
            row.word for row in self.matches if row.status in {"related", "missing"}
        ]

    @property
    def related_words(self) -> list[str]:
        return [row.word for row in self.matches if row.status == "related"]

    @property
    def coverage_percent(self) -> float | None:
        return 100 * self.covered_words / len(self.matches) if self.matches else None


def compare_inventories(
    deck: Inventory, frequent: Inventory, *, limit: int | None = None
) -> LexicalCoverage:
    validate_limit(limit)
    if deck.profile != frequent.profile:
        raise ValueError(
            "Normalization profiles differ; regenerate both inventories with the same environment"
        )
    deck_forms = set(deck.words)
    lemmas: dict[str, set[str]] = defaultdict(set)
    roots: dict[str, set[str]] = defaultdict(set)
    entries: dict[str, list[Lexeme]] = defaultdict(list)
    for word in deck.lexemes:
        lemmas[word.lemma].add(word.form)
        roots[word.root].add(word.form)
    for word in frequent.lexemes:
        entries[word.form].append(word)
    rows: list[Match] = []
    missing_lemmas: dict[str, None] = {}
    for rank, form in enumerate(frequent.words[:limit], 1):
        status: Literal["exact", "lemma", "related", "missing"]
        entry = entries[form]
        entry_lemmas = sorted({word.lemma for word in entry})
        entry_roots = sorted({word.root for word in entry})
        if form in deck_forms:
            status, evidence = "exact", {form}
        else:
            evidence = {
                value for lemma in entry_lemmas for value in lemmas.get(lemma, ())
            }
            if evidence:
                status = "lemma"
            else:
                evidence = {
                    value for root in entry_roots for value in roots.get(root, ())
                }
                status = "related" if evidence else "missing"
        if status in {"related", "missing"}:
            for lemma in entry_lemmas:
                missing_lemmas.setdefault(lemma, None)
        rows.append(
            Match(
                rank,
                form,
                " | ".join(entry_lemmas),
                " | ".join(entry_roots),
                status,
                " | ".join(sorted(evidence)),
            )
        )
    return LexicalCoverage(rows, list(missing_lemmas))


def save_coverage_report(result: LexicalCoverage, path: Path) -> None:
    save_csv(
        (vars(row) for row in result.matches),
        path,
        [field.name for field in fields(Match)],
    )
