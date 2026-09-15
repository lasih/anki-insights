"""Bounded iteration shared by offline analysis and external adapters."""

from collections.abc import Iterable, Iterator
from itertools import islice
from typing import TypeVar

T = TypeVar("T")


def validate_limit(limit: int | None) -> None:
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer")


def unique(items: Iterable[T]) -> Iterator[T]:
    seen: set[T] = set()
    for item in items:
        if item not in seen:
            seen.add(item)
            yield item


def batches(items: Iterable[T], size: int) -> Iterator[list[T]]:
    """Consume an iterable in bounded, ordered batches."""
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValueError("batch size must be a positive integer")
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch
