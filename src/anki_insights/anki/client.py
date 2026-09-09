"""Validated AnkiConnect transport with explicit ownership and partial outcomes."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Any

import requests

from anki_insights.utils import batches

logger = logging.getLogger(__name__)
_READ_ACTIONS = frozenset(
    {
        "version",
        "deckNames",
        "modelNames",
        "modelFieldNames",
        "findNotes",
        "notesInfo",
        "findCards",
        "cardsInfo",
    }
)


class AnkiClientError(RuntimeError):
    """Base error retained for compatibility with existing client code."""


class AnkiTransportError(AnkiClientError):
    """A connection/HTTP failure; writes may already have reached Anki."""

    def __init__(self, action: str, *, outcome_unknown: bool) -> None:
        self.action = action
        self.outcome_unknown = outcome_unknown
        guidance = (
            "The operation may have completed; inspect Anki before retrying."
            if outcome_unknown
            else "Check that Anki is open and AnkiConnect is enabled."
        )
        super().__init__(f"AnkiConnect {action} failed. {guidance}")


class AnkiBatchError(AnkiClientError):
    """Earlier batches completed; the failed batch may have an uncertain outcome.

    ``completed`` contains confirmed addNotes results (including rejected None
    entries), or IDs for successful tag/delete batches. Never blindly replay it.
    """

    def __init__(
        self, action: str, completed: Sequence[int | None], failed_batch: int
    ) -> None:
        self.action = action
        self.completed = tuple(completed)
        self.failed_batch = failed_batch
        super().__init__(
            f"AnkiConnect {action} failed in batch {failed_batch}; "
            f"{len(completed)} prior items completed. Inspect Anki before retrying."
        )


class AnkiClient:
    """Synchronous, single-owner client; not safe to share across threads.

    Requests are bounded by ``batch_size``. Transient reads retry; writes never
    replay automatically. Injected sessions are caller-owned and never closed.
    """

    def __init__(
        self,
        url: str,
        timeout: float = 60,
        max_retries: int = 3,
        retry_backoff: float = 1.0,
        api_key: str | None = None,
        batch_size: int = 500,
        *,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if timeout <= 0 or max_retries < 1 or batch_size < 1 or retry_backoff < 0:
            raise ValueError("Invalid timeout, retry, or batch settings")
        self.api_key = (
            api_key if api_key is not None else os.environ.get("ANKI_CONNECT_API_KEY")
        )
        self.batch_size, self.url, self.timeout = batch_size, url, timeout
        self.max_retries, self.retry_backoff = max_retries, retry_backoff
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._sleep = sleep
        self._closed = False

    def _request(self, action: str, params: dict[str, Any]) -> Any:
        payload = {"action": action, "version": 6, "params": params}
        if self.api_key:
            payload["key"] = self.api_key
        response = self._session.post(self.url, json=payload, timeout=self.timeout)
        try:
            response.raise_for_status()
            try:
                data = response.json()
            except ValueError as exc:
                raise AnkiClientError("Invalid JSON response from AnkiConnect") from exc
            if (
                not isinstance(data, dict)
                or "error" not in data
                or "result" not in data
            ):
                raise AnkiClientError(
                    "AnkiConnect response requires 'result' and 'error' keys"
                )
            if data["error"] is not None:
                raise AnkiClientError(str(data["error"]))
            return data["result"]
        finally:
            response.close()

    @staticmethod
    def _transient(exc: requests.RequestException) -> bool:
        if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
            return True
        return (
            isinstance(exc, requests.HTTPError)
            and exc.response is not None
            and (
                exc.response.status_code == 429 or 500 <= exc.response.status_code < 600
            )
        )

    def _invoke(self, action: str, **params: Any) -> Any:
        if self._closed:
            raise AnkiClientError("AnkiClient is closed")
        read = action in _READ_ACTIONS
        attempts = self.max_retries if read else 1
        for attempt in range(attempts):
            try:
                return self._request(action, params)
            except requests.RequestException as exc:
                if not self._transient(exc) or attempt + 1 == attempts:
                    raise AnkiTransportError(action, outcome_unknown=not read) from exc
                delay = min(self.retry_backoff * (2 ** min(attempt, 10)), 30.0)
                # Do not log request URLs, parameters or exception bodies: keys
                # and private note content can be present in each of these.
                logger.warning(
                    "Retrying AnkiConnect %s (%d/%d) in %.1fs",
                    action,
                    attempt + 1,
                    attempts,
                    delay,
                )
                self._sleep(delay)
        raise AssertionError("Unreachable: attempts is positive")

    @staticmethod
    def _ids(result: Any, action: str) -> list[int]:
        if not isinstance(result, list) or any(type(n) is not int for n in result):
            raise AnkiClientError(f"Invalid {action} result")
        if len(set(result)) != len(result):
            raise AnkiClientError(f"{action} returned repeated IDs")
        return result

    def find_notes(self, query: str) -> list[int]:
        return self._ids(self._invoke("findNotes", query=query), "findNotes")

    def iter_notes(self, note_ids: Iterable[int]) -> Iterator[dict[str, Any]]:
        """Fetch only the next batch when consumed and retain requested order."""
        for batch in batches(note_ids, self.batch_size):
            self._ids(batch, "notesInfo request")
            result = self._invoke("notesInfo", notes=batch)
            if not isinstance(result, list) or any(
                not isinstance(note, dict) or type(note.get("noteId")) is not int
                for note in result
            ):
                raise AnkiClientError("Invalid notesInfo result")
            by_id = {note["noteId"]: note for note in result}
            if set(by_id) != set(batch) or len(result) != len(batch):
                raise AnkiClientError("notesInfo returned missing or unexpected notes")
            yield from (by_id[note_id] for note_id in batch)

    def get_notes(self, note_ids: Iterable[int]) -> list[dict[str, Any]]:
        return list(self.iter_notes(note_ids))

    def add_notes(self, notes: Iterable[dict[str, Any]]) -> list[int | None]:
        completed: list[int | None] = []
        for index, batch in enumerate(batches(notes, self.batch_size), 1):
            try:
                result = self._invoke("addNotes", notes=batch)
                if (
                    not isinstance(result, list)
                    or len(result) != len(batch)
                    or any(n is not None and type(n) is not int for n in result)
                ):
                    raise AnkiClientError(
                        "Invalid addNotes result; inspect Anki before retrying"
                    )
            except AnkiClientError as exc:
                if completed:
                    raise AnkiBatchError("addNotes", completed, index) from exc
                raise
            completed.extend(result)
        return completed

    def _write_ids(self, action: str, note_ids: Iterable[int], **params: Any) -> None:
        completed: list[int] = []
        for index, batch in enumerate(batches(note_ids, self.batch_size), 1):
            try:
                self._invoke(action, notes=batch, **params)
            except AnkiClientError as exc:
                if completed:
                    raise AnkiBatchError(action, completed, index) from exc
                raise
            completed.extend(batch)

    def add_tags(self, note_ids: Iterable[int], tag: str) -> None:
        self._write_ids("addTags", note_ids, tags=tag)

    def delete_notes(self, note_ids: Iterable[int]) -> None:
        self._write_ids("deleteNotes", note_ids)

    def create_deck(self, deck_name: str) -> None:
        self._invoke("createDeck", deck=deck_name)

    def close(self) -> None:
        if not self._closed and self._owns_session:
            self._session.close()
        self._closed = True

    def __enter__(self) -> AnkiClient:
        if self._closed:
            raise AnkiClientError("AnkiClient is closed")
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def version(self) -> int:
        result = self._invoke("version")
        if type(result) is not int or result < 1:
            raise AnkiClientError("Invalid version result")
        return result

    def _names(self, action: str, **params: Any) -> list[str]:
        result = self._invoke(action, **params)
        if not isinstance(result, list) or any(
            not isinstance(name, str) for name in result
        ):
            raise AnkiClientError(f"Invalid {action} result")
        return result

    def deck_names(self) -> list[str]:
        return self._names("deckNames")

    def model_names(self) -> list[str]:
        return self._names("modelNames")

    def model_field_names(self, model_name: str) -> list[str]:
        return self._names("modelFieldNames", modelName=model_name)
