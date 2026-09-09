from unittest.mock import Mock

import pytest
import requests

from anki_insights import AnkiClient, AnkiClientError


def response(result=None, error=None):
    reply = Mock()
    reply.json.return_value = {"result": result, "error": error}
    return reply


def client_with(*replies, **kwargs):
    client = AnkiClient("http://test", retry_backoff=0, **kwargs)
    client._session.post = Mock(side_effect=replies)
    return client


def test_reads_retry_and_include_api_key():
    client = client_with(requests.Timeout(), response([1]), api_key="test-key")
    assert client.find_notes('deck:"English"') == [1]
    assert client._session.post.call_count == 2
    assert client._session.post.call_args.kwargs["json"]["key"] == "test-key"


def test_writes_are_never_replayed_after_uncertain_failure():
    client = client_with(requests.Timeout(), response([1]))
    with pytest.raises(AnkiClientError, match="may have completed"):
        client.add_notes([{"fields": {"Front": "hello"}}])
    assert client._session.post.call_count == 1


@pytest.mark.parametrize("payload", [[], {}, {"result": 1}, {"error": None}])
def test_malformed_envelopes_are_rejected(payload):
    reply = response()
    reply.json.return_value = payload
    with pytest.raises(AnkiClientError):
        client_with(reply).version()


def test_api_errors_are_not_retried():
    client = client_with(response(error="unknown action"))
    with pytest.raises(AnkiClientError, match="unknown action"):
        client.version()
    assert client._session.post.call_count == 1


def test_invalid_json_is_reported():
    reply = response()
    reply.json.side_effect = ValueError("bad json")
    with pytest.raises(AnkiClientError, match="Invalid JSON"):
        client_with(reply).version()


def test_notes_are_batched_and_preserve_requested_order():
    client = client_with(
        response([{"noteId": 2}, {"noteId": 1}]),
        response([{"noteId": 3}]),
        batch_size=2,
    )
    assert [n["noteId"] for n in client.get_notes([1, 2, 3])] == [1, 2, 3]
    assert client._session.post.call_count == 2


@pytest.mark.parametrize("result", [None, [{}], [{"noteId": 99}], []])
def test_missing_notes_abort_instead_of_silently_changing_analysis(result):
    with pytest.raises(AnkiClientError, match="notesInfo"):
        client_with(response(result)).get_notes([1])


def test_empty_requests_make_no_http_calls():
    client = client_with()
    assert client.get_notes([]) == []
    assert client.add_notes([]) == []
    client.add_tags([], "tag")
    client.delete_notes([])
    client._session.post.assert_not_called()


@pytest.mark.parametrize(
    "kwargs",
    [{"max_retries": 0}, {"timeout": 0}, {"batch_size": 0}, {"retry_backoff": -1}],
)
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        AnkiClient("http://test", **kwargs)


def test_context_closes_session():
    client = client_with()
    client._session.close = Mock()
    with client:
        pass
    client._session.close.assert_called_once()


@pytest.mark.parametrize("result", [None, [True], [1, 1], ["1"]])
def test_find_notes_validates_ids(result):
    with pytest.raises(AnkiClientError):
        client_with(response(result)).find_notes("deck:a")


@pytest.mark.parametrize("result", [None, [], [True], [1, 2]])
def test_add_notes_validates_corresponding_results(result):
    with pytest.raises(AnkiClientError, match="inspect Anki"):
        client_with(response(result)).add_notes([{"fields": {"Front": "x"}}])
