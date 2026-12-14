import json
from unittest.mock import MagicMock

import pytest

from core.cache import ResponseCache
from core.gateway import DirectModelGateway, GatewayError


def test_missing_keys_records_clear_error_and_uses_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    gw = DirectModelGateway(cache=ResponseCache("gw_test", cache_dir=tmp_path / "c"))
    gw.gemini_key = None
    gw.anthropic_key = None
    gw.openai_key = None

    meta = gw.call_agent_with_meta("Ministry 11: Young Viewer", "ROUND 3 FINAL BINDING VOTE")
    parsed = json.loads(meta["text"])
    assert parsed["verdict"] == "APPROVE"
    assert parsed["score"] == 85
    assert meta["fallback"] is True

    usage = gw.get_run_usage()
    assert usage["mode"] == "deterministic_fallback"
    assert usage["total_tokens"] == 0
    assert usage["estimated_cost_usd"] == 0.0
    assert any("MISSING KEY" in err for err in usage["errors"])


def test_strict_api_raises_when_missing_key(monkeypatch, tmp_path):
    gw = DirectModelGateway(strict_api=True, cache=ResponseCache("gw_strict", cache_dir=tmp_path / "c"))
    gw.gemini_key = None
    gw.anthropic_key = None
    gw.openai_key = None

    with pytest.raises(GatewayError) as exc_info:
        gw.call_agent_with_meta("sys", "usr")
    assert exc_info.value.category == "missing_api_key"


def test_retries_on_429_quota_then_succeeds_and_caches(monkeypatch, tmp_path):
    sleeps = []
    gw = DirectModelGateway(
        sleep_fn=lambda s: sleeps.append(s),
        cache=ResponseCache("gw_retry", cache_dir=tmp_path / "c"),
    )
    gw.gemini_key = None
    gw.anthropic_key = None
    gw.openai_key = "sk-test-key"
    gw.default_frontier_model = "gpt-4o"

    resp_429 = MagicMock(status_code=429, text='{"error": {"message": "insufficient_quota"}}')
    resp_200 = MagicMock(status_code=200)
    resp_200.json.return_value = {
        "choices": [{"message": {"content": "Verified response"}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 500},
    }

    calls = {"n": 0}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["n"] += 1
        return resp_429 if calls["n"] == 1 else resp_200

    monkeypatch.setattr("core.gateway.requests.post", fake_post)

    first = gw.call_agent_with_meta("sys", "ROUND 1 test")
    assert first["text"] == "Verified response"
    assert first["cached"] is False
    assert len(sleeps) == 1
    assert first["prompt_tokens"] == 1000
    assert first["completion_tokens"] == 500
    assert first["cost_usd"] > 0

    # Second identical call hits disk cache (no extra HTTP call)
    second = gw.call_agent_with_meta("sys", "ROUND 1 test")
    assert second["cached"] is True
    assert calls["n"] == 2
    usage = gw.get_run_usage()
    assert usage["api_calls"] == 1
    assert usage["cache_hits"] == 1
    assert usage["mode"] == "live_api"


def test_quota_exhaustion_after_retries_reports_error_and_falls_back(monkeypatch, tmp_path):
    sleeps = []
    gw = DirectModelGateway(
        sleep_fn=lambda s: sleeps.append(s),
        cache=ResponseCache("gw_quota", cache_dir=tmp_path / "c"),
    )
    gw.gemini_key = None
    gw.anthropic_key = None
    gw.openai_key = "sk-test-key"
    gw.max_retries = 2

    resp_429 = MagicMock(status_code=429, text="RESOURCE_EXHAUSTED quota exceeded")
    monkeypatch.setattr("core.gateway.requests.post", lambda *a, **kw: resp_429)

    res = gw.call_agent_with_meta("Ministry 04: Titles & Thumbnails", "ROUND 1 test")
    assert res["fallback"] is True
    assert len(sleeps) == 2
    usage = gw.get_run_usage()
    assert any("QUOTA" in err for err in usage["errors"])
