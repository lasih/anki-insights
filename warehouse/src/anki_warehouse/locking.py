"""Nonblocking, reentrant process locks for shared warehouse paths."""

import fcntl
import os
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from functools import wraps
from inspect import signature
from pathlib import Path
from threading import local
from typing import ParamSpec, TypeVar

_state = local()
P = ParamSpec("P")
R = TypeVar("R")


@contextmanager
def path_lock(path: Path) -> Iterator[None]:
    """Nested calls in one thread share a lock; competing work fails immediately."""
    path = path.resolve()
    key = (os.getpid(), path)
    if not hasattr(_state, "held"):
        _state.held = set()
    if key in _state.held:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never unlink lock files: another process may already have their inode open.
    with path.with_name(f".{path.name}.warehouse.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(
                f"Another warehouse command is using {path}; retry when it finishes"
            ) from exc
        _state.held.add(key)
        try:
            yield
        finally:
            _state.held.remove(key)
            fcntl.flock(handle, fcntl.LOCK_UN)


def locked(*parameters: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Hold locks on named Path arguments for the entire operation."""

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        call_signature = signature(function)

        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            bound = call_signature.bind(*args, **kwargs)
            bound.apply_defaults()
            paths = {Path(bound.arguments[name]).resolve() for name in parameters}
            with ExitStack() as stack:
                for path in sorted(paths):
                    stack.enter_context(path_lock(path))
                return function(*args, **kwargs)

        return wrapped

    return decorate
