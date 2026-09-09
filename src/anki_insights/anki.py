from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, List, Optional, cast

import requests

logger = logging.getLogger(__name__)


class AnkiClientError(RuntimeError):
    pass


class AnkiClient:
    """Client for the AnkiConnect HTTP API.

    Provides connection pooling, retry logic for transient failures, and
    response validation. Reads are retried; uncertain writes are never replayed.
    """

    def __init__(
        self,
        url: str,
        timeout: int = 60,
        max_retries: int = 3,
        retry_backoff: float = 1.0,
        api_key: str | None = None,
        batch_size: int = 500,
    ) -> None:
        if timeout <= 0 or max_retries < 1 or batch_size < 1 or retry_backoff < 0:
            raise ValueError("Invalid timeout, retry, or batch settings")
        self.api_key = (
            api_key if api_key is not None else os.environ.get("ANKI_CONNECT_API_KEY")
        )
        self.batch_size = batch_size
        self.url = url
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self._session = requests.Session()

    def _invoke(self, action: str, **params: Any) -> Any:
        last_exc: Exception | None = None

        read_actions = {
            "version",
            "deckNames",
            "modelNames",
            "modelFieldNames",
            "findNotes",
            "notesInfo",
            "findCards",
            "cardsInfo",
        }
        attempts = self.max_retries if action in read_actions else 1
        payload = {"action": action, "version": 6, "params": params}
        if self.api_key:
            payload["key"] = self.api_key
        for attempt in range(attempts):
            try:
                response = self._session.post(
                    self.url,
                    json=payload,
                    timeout=self.timeout,
                )
                response.raise_for_status()
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < attempts - 1:
                    wait = self.retry_backoff * (2**attempt)
                    logger.warning(
                        "AnkiConnect request failed (attempt %d/%d): %s. "
                        "Retrying in %.1fs...",
                        attempt + 1,
                        self.max_retries,
                        exc,
                        wait,
                    )
                    time.sleep(wait)
                    continue
                raise AnkiClientError(
                    f"AnkiConnect {action} failed at {self.url}. "
                    + (
                        "Check that Anki is open and AnkiConnect is enabled."
                        if action in read_actions
                        else "The operation may have completed; "
                        "inspect Anki before retrying."
                    )
                ) from exc

            try:
                data = response.json()
            except ValueError as exc:
                raise AnkiClientError(
                    f"Invalid JSON response from AnkiConnect: {exc}"
                ) from exc

            if not isinstance(data, dict):
                raise AnkiClientError(
                    f"Unexpected response shape from AnkiConnect: {type(data).__name__}"
                )

            if "error" not in data:
                raise AnkiClientError("AnkiConnect response missing 'error' key")
            if data.get("error"):
                raise AnkiClientError(data["error"])

            if "result" not in data:
                raise AnkiClientError("AnkiConnect response missing 'result' key")

            return data["result"]

        # Should never reach here, but satisfy type checkers
        raise AnkiClientError("AnkiConnect request failed") from last_exc

    def find_notes(self, query: str) -> List[int]:
        result = self._invoke("findNotes", query=query)
        if not isinstance(result, list) or any(type(n) is not int for n in result):
            raise AnkiClientError("Invalid findNotes result")
        if len(set(result)) != len(result):
            raise AnkiClientError("findNotes returned repeated note IDs")
        return result

    def get_notes(self, note_ids: List[int]) -> List[Dict[str, Any]]:
        if not note_ids:
            return []
        notes: List[Dict[str, Any]] = []
        for start in range(0, len(note_ids), self.batch_size):
            batch = note_ids[start : start + self.batch_size]
            result = self._invoke("notesInfo", notes=batch)
            if not isinstance(result, list) or any(
                not isinstance(note, dict) or "noteId" not in note for note in result
            ):
                raise AnkiClientError("Invalid notesInfo result")
            by_id = {note["noteId"]: note for note in result}
            if set(by_id) != set(batch) or len(result) != len(batch):
                raise AnkiClientError("notesInfo returned missing or unexpected notes")
            notes.extend(by_id[note_id] for note_id in batch)
        return notes

    def add_notes(self, notes: List[Dict[str, Any]]) -> List[Optional[int]]:
        if not notes:
            return []
        result = self._invoke("addNotes", notes=notes)
        if (
            not isinstance(result, list)
            or len(result) != len(notes)
            or any(n is not None and type(n) is not int for n in result)
        ):
            raise AnkiClientError(
                "Invalid addNotes result; inspect Anki before retrying"
            )
        return result

    def add_tags(self, note_ids: List[int], tag: str) -> None:
        if note_ids:
            self._invoke("addTags", notes=note_ids, tags=tag)

    def create_deck(self, deck_name: str) -> None:
        self._invoke("createDeck", deck=deck_name)

    def delete_notes(self, note_ids: List[int]) -> None:
        if note_ids:
            self._invoke("deleteNotes", notes=note_ids)

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> AnkiClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def version(self) -> int:
        return cast(int, self._invoke("version"))

    def deck_names(self) -> List[str]:
        return cast(List[str], self._invoke("deckNames"))

    def model_names(self) -> List[str]:
        return cast(List[str], self._invoke("modelNames"))

    def model_field_names(self, model_name: str) -> List[str]:
        return cast(List[str], self._invoke("modelFieldNames", modelName=model_name))
