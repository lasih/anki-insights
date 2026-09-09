import json
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock

import pytest

from anki_insights.deduplicate import (
    DedupConfig,
    Deduplicator,
    _load_token_cache,
    run_deduplication,
)
from anki_insights.tokenizers import MandarinTokenizer


class Words:
    def tokenize(self, text):
        return set(text.lower().split())


CASES = json.loads((Path(__file__).parent / "fixtures/dedup_legacy.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"notes-{len(c['notes'])}")
def test_frozen_pre_revamp_outputs(case):
    seed = set(case["initial_seen"])
    result = asdict(Deduplicator(Words(), "Front").analyze(case["notes"], seed))
    result["seen_tokens"] = sorted(result["seen_tokens"])
    assert result == case["expected"]
    assert seed == set(case["initial_seen"])


def test_mandarin_traditional_and_simplified_remain_equivalent():
    tokenizer = MandarinTokenizer()
    assert tokenizer.tokenize("我喜歡學習中文") == tokenizer.tokenize("我喜欢学习中文")


def setup_run(monkeypatch, tmp_path, **kwargs):
    client = Mock()
    client.find_notes.return_value = [2, 1]
    client.get_notes.return_value = [
        {"noteId": 2, "fields": {"Front": {"value": "apple banana"}}},
        {"noteId": 1, "fields": {"Front": {"value": "banana"}}},
    ]
    monkeypatch.setattr("anki_insights.deduplicate.AnkiClient", lambda url: client)
    config = DedupConfig(
        "http://test",
        'English "words"',
        "Front",
        str(tmp_path / "report.csv"),
        **kwargs,
    )
    return client, config


def test_live_workflow_preserves_order_and_tagging(monkeypatch, tmp_path):
    client, config = setup_run(monkeypatch, tmp_path)
    result = run_deduplication(config, Words())
    assert result.keep_ids == [2]
    assert result.duplicate_ids == [1]
    client.add_tags.assert_called_once_with([1], "token_duplicate")
    assert (tmp_path / "report.csv").exists()


def test_dry_run_does_not_tag_or_modify_cache(monkeypatch, tmp_path):
    cache = tmp_path / "cache.json"
    cache.write_text('["old"]')
    client, config = setup_run(
        monkeypatch, tmp_path, dry_run=True, token_cache_path=str(cache)
    )
    run_deduplication(config, Words())
    client.add_tags.assert_not_called()
    assert cache.read_text() == '["old"]'


def test_tag_failure_does_not_advance_cache(monkeypatch, tmp_path):
    cache = tmp_path / "cache.json"
    cache.write_text('["old"]')
    client, config = setup_run(monkeypatch, tmp_path, token_cache_path=str(cache))
    client.add_tags.side_effect = RuntimeError("failed")
    with pytest.raises(RuntimeError):
        run_deduplication(config, Words())
    assert cache.read_text() == '["old"]'
    assert (tmp_path / "report.csv").exists()


@pytest.mark.parametrize("data", ['{"foo": 1}', '"abc"', "[1, 2]", "null", "{broken"])
def test_corrupt_cache_cannot_seed_fake_tokens(tmp_path, data):
    path = tmp_path / "cache.json"
    path.write_text(data)
    assert _load_token_cache(str(path)) == set()


def test_missing_field_aborts_before_tagging(monkeypatch, tmp_path):
    client, config = setup_run(monkeypatch, tmp_path)
    client.get_notes.return_value[0]["fields"] = {"Other": {"value": "x"}}
    with pytest.raises(ValueError, match="Missing required fields"):
        run_deduplication(config, Words())
    client.add_tags.assert_not_called()
