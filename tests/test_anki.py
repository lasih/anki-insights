"""Request batching and partial failures without a running Anki instance."""

import pytest

from anki_insights import anki


def test_field_batches_preserve_ids_and_request_individual_confirmations(monkeypatch):
    updates = [{"id": i, "fields": {"Reading": str(i)}} for i in range(1, 202)]
    requests = []

    def call(action, **params):
        if action == "multi":
            assert all(
                item["version"] == 6 and item["action"] == "updateNoteFields"
                for item in params["actions"]
            )
            requests.append([item["params"]["note"] for item in params["actions"]])
            return [{"error": None, "result": None} for _ in params["actions"]]
        assert action == "updateNoteFields"
        requests.append([params["note"]])

    monkeypatch.setattr(anki, "call", call)
    anki.update_fields(updates)
    assert [len(batch) for batch in requests] == [50, 50, 50, 50, 1]
    assert [note for batch in requests for note in batch] == updates


@pytest.mark.parametrize(
    "failure",
    [
        None,
        [],
        [None] * 50,
        [{"error": None}] * 50,
        [{"error": "locked", "result": None}] * 50,
    ],
)
def test_failed_batch_stops_before_following_batch(monkeypatch, failure):
    calls = []

    def call(action, **params):
        calls.append(action)
        return failure

    monkeypatch.setattr(anki, "call", call)
    with pytest.raises(anki.AnkiError, match="(?i)preview"):
        anki.update_fields(
            [{"id": i, "fields": {"Reading": "x"}} for i in range(1, 101)]
        )
    assert calls == ["multi"]
