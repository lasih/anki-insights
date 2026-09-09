"""Bounded NLP batching and an explicit per-run LRU for deterministic tokenizers."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Iterator
from typing import Protocol, runtime_checkable

from anki_insights.utils import batches

from . import Tokenizer


@runtime_checkable
class BatchTokenizer(Protocol):
    def tokenize_many(self, texts: Iterable[str]) -> Iterator[set[str]]: ...


def tokenize_many(
    tokenizer: Tokenizer,
    texts: Iterable[str],
    *,
    batch_size: int = 128,
) -> Iterator[set[str]]:
    """Use native batching when supported; preserve order for custom tokenizers."""
    for batch in batches(texts, batch_size):
        results = (
            list(tokenizer.tokenize_many(batch))
            if isinstance(tokenizer, BatchTokenizer)
            else [tokenizer.tokenize(text) for text in batch]
        )
        if len(results) != len(batch):
            raise ValueError("Batch tokenizer returned a different number of results")
        yield from results


class CachedTokenizer:
    """Bounded, instance-local cache. Wrap only deterministic tokenizers.

    Returned sets are fresh, so a consumer cannot mutate cached vocabulary.
    Long texts bypass persistent storage. No process-global state or disk cache
    can mix language/model configurations. Instances are not thread-safe.
    """

    def __init__(
        self, tokenizer: Tokenizer, max_entries: int = 4096, max_chars: int = 8192
    ) -> None:
        if max_entries < 1 or max_chars < 1:
            raise ValueError("Cache limits must be positive")
        self.tokenizer = tokenizer
        self.max_entries = max_entries
        self.max_chars = max_chars
        self._cache: OrderedDict[str, frozenset[str]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def tokenize(self, text: str) -> set[str]:
        if text in self._cache:
            self.hits += 1
            self._cache.move_to_end(text)
            return set(self._cache[text])
        self.misses += 1
        tokens = self.tokenizer.tokenize(text)
        self._remember(text, tokens)
        return set(tokens)

    def _remember(self, text: str, tokens: set[str]) -> None:
        if len(text) <= self.max_chars:
            self._cache[text] = frozenset(tokens)
            self._cache.move_to_end(text)
            if len(self._cache) > self.max_entries:
                self._cache.popitem(last=False)

    def tokenize_many(self, texts: Iterable[str]) -> Iterator[set[str]]:
        for batch in batches(texts, 128):
            found: dict[str, set[str]] = {}
            missing = []
            for text in dict.fromkeys(batch):
                if text in self._cache:
                    found[text] = set(self._cache[text])
                    self._cache.move_to_end(text)
                else:
                    missing.append(text)
            for text, tokens in zip(
                missing, tokenize_many(self.tokenizer, missing), strict=True
            ):
                found[text] = tokens
                self._remember(text, tokens)
            self.misses += len(missing)
            self.hits += len(batch) - len(missing)
            for text in batch:
                yield set(found[text])

    def clear(self) -> None:
        self._cache.clear()
        self.hits = self.misses = 0

    def __len__(self) -> int:
        return len(self._cache)