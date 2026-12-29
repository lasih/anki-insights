import pytest

from anki_insights import anki


@pytest.fixture(autouse=True)
def block_live_anki(monkeypatch):
    def unexpected_call(action, **params):
        pytest.fail(f"Unexpected AnkiConnect call: {action}")

    monkeypatch.setattr(anki, "call", unexpected_call)


@pytest.fixture
def five_decks(monkeypatch, tmp_path, tmp_path_factory):
    """Exercise a paired workflow independently of the example's flip settings."""
    import json
    from pathlib import Path

    from anki_insights import config

    path = Path(__file__).resolve().parents[1] / "examples/five-decks.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["flip_pairs"] = [["en", "es"]]
    data["word_lists"] = str(tmp_path / "word-lists.json")
    local = tmp_path_factory.mktemp("local") / "workflow.json"
    local.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(config, "LOCAL_CONFIG", local)


@pytest.fixture
def mock_actions(monkeypatch):
    """Run individual mock Anki actions, including those inside a v6 multi request."""

    def install(handle):
        def call(action, **params):
            if action != "multi":
                return handle(action, **params)
            replies = []
            for item in params["actions"]:
                assert item["version"] == 6
                value = handle(item["action"], **item["params"])
                replies.append({"result": value, "error": None})
            return replies

        monkeypatch.setattr(anki, "call", call)

    return install
