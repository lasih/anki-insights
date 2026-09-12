from unittest.mock import Mock

import pytest
import requests

from anki_insights.anki import AnkiClient, AnkiClientError, deck_query


def test_quoted_deck_query():
    assert deck_query('a "quote" \\ path') == 'deck:"a \\"quote\\" \\\\ path"'


def test_client_request_contract(monkeypatch):
    response = Mock()
    response.json.return_value = {"result": [10], "error": None}
    post = Mock(return_value=response)
    monkeypatch.setattr("anki_insights.anki.requests.post", post)
    assert AnkiClient("http://test", timeout=12).find_notes('deck:"test"') == [10]
    post.assert_called_once_with(
        "http://test",
        json={"action": "findNotes", "version": 6, "params": {"query": 'deck:"test"'}},
        timeout=12,
    )
    response.raise_for_status.assert_called_once()


@pytest.mark.parametrize(
    "error", [requests.ConnectionError, requests.Timeout, requests.HTTPError]
)
def test_transport_errors(monkeypatch, error):
    monkeypatch.setattr(
        "anki_insights.anki.requests.post", Mock(side_effect=error("failed"))
    )
    with pytest.raises(AnkiClientError, match="request failed"):
        AnkiClient().find_notes("x")


@pytest.mark.parametrize(
    "payload", [None, [], {}, {"result": None}, {"result": None, "error": "bad query"}]
)
def test_invalid_responses(monkeypatch, payload):
    response = Mock()
    response.json.return_value = payload
    monkeypatch.setattr("anki_insights.anki.requests.post", Mock(return_value=response))
    with pytest.raises(AnkiClientError):
        AnkiClient().find_notes("x")


def test_invalid_json(monkeypatch):
    response = Mock()
    response.json.side_effect = ValueError("invalid")
    monkeypatch.setattr("anki_insights.anki.requests.post", Mock(return_value=response))
    with pytest.raises(AnkiClientError, match="invalid JSON"):
        AnkiClient().find_notes("x")


def test_batching_preserves_order_and_failed_creation_slots(monkeypatch):
    client = AnkiClient(batch_size=2)
    invoke = Mock(side_effect=[[1, 2], [3, 4], [5]])
    monkeypatch.setattr(client, "_invoke", invoke)
    assert client.get_notes([1, 2, 3, 4, 5]) == [1, 2, 3, 4, 5]
    assert [call.kwargs["notes"] for call in invoke.call_args_list] == [
        [1, 2],
        [3, 4],
        [5],
    ]
    invoke.reset_mock(side_effect=True)
    invoke.side_effect = [[101, None], [103]]
    assert client.add_notes([{}, {}, {}]) == [101, None, 103]
    invoke.reset_mock(side_effect=True)
    client.add_tags([1, 2, 3], "flag")
    assert [call.kwargs for call in invoke.call_args_list] == [
        {"notes": [1, 2], "tags": "flag"},
        {"notes": [3], "tags": "flag"},
    ]
    invoke.reset_mock()
    assert client.get_notes([]) == client.add_notes([]) == []
    client.add_tags([], "flag")
    invoke.assert_not_called()


def test_invalid_batch_size():
    with pytest.raises(ValueError):
        AnkiClient(batch_size=0)
