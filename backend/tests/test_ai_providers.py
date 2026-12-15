"""AI provider abstraction tests: defaults, consent, credential safety and failures."""
from __future__ import annotations

import json

import httpx
import pytest

from app.services.ai import providers
from app.services.ai.base import AIProviderError, extract_json_object


def _fake_client(handler, calls: list):
    def factory(timeout):
        def wrapped(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return handler(request)

        return httpx.Client(transport=httpx.MockTransport(wrapped), timeout=timeout)

    return factory


def test_default_provider_is_free_builtin(client):
    data = client.get("/api/settings").json()
    ai = data["ai"]
    assert ai["active_provider"] == "builtin"
    assert ai["api_key_set"] is False
    assert ai["external_ai_ready"] is False
    assert all(p["may_cost_money"] is False for p in ai["providers"] if p["id"] != "openai_compatible")
    ids = {p["id"] for p in ai["providers"]}
    assert {"builtin", "ollama", "openai_compatible"} <= ids
    # built-in connectivity test makes no network requests
    res = client.post("/api/settings/ai/test").json()
    assert res["ok"] is True and "built-in" in res["message"].lower()


def test_openai_provider_requires_key_and_model(client):
    r = client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "gpt-x"})
    assert r.status_code == 422
    assert "API key" in r.json()["detail"]
    r = client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "", "api_key": "sk-abc12345"})
    assert r.status_code == 422
    assert "model" in r.json()["detail"].lower()
    r = client.put("/api/settings/ai", json={"provider": "ollama", "model": ""})
    assert r.status_code == 422
    r = client.put("/api/settings/ai", json={"provider": "not-a-provider"})
    assert r.status_code == 422
    r = client.put("/api/settings/ai", json={"provider": "ollama", "model": "llama3.2", "base_url": "ftp://bad"})
    assert r.status_code == 422


def test_api_key_is_stored_but_never_returned_or_leaked(client):
    secret = "sk-super-secret-key-987654"
    r = client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "gpt-4o-mini", "api_key": secret, "base_url": "https://api.openai.com/v1"})
    assert r.status_code == 200
    ai = r.json()
    assert ai["api_key_set"] is True
    assert ai["api_key_last4"] == "7654"
    assert secret not in json.dumps(ai)
    assert ai["warnings"], "configured external provider without consent must warn"
    settings_text = client.get("/api/settings").text
    assert secret not in settings_text
    health_text = client.get("/api/health").text
    assert secret not in health_text
    export_text = client.get("/api/settings/export").text
    assert secret not in export_text
    assert "api_key_configured" in export_text


def test_clearing_key_and_switching_back_to_builtin(client):
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "m", "api_key": "sk-12345678"})
    r = client.put("/api/settings/ai", json={"provider": "builtin", "clear_api_key": True})
    ai = r.json()
    assert ai["active_provider"] == "builtin"
    assert ai["api_key_set"] is False
    assert ai["model"] is None


def test_external_call_requires_consent_and_makes_no_request_without_it(client, app_env, monkeypatch):
    calls: list[httpx.Request] = []
    monkeypatch.setattr(providers, "_client", _fake_client(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": true}'}}]}), calls))
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock-model", "api_key": "sk-consent-test", "base_url": "https://mock.example/v1"})
    result = providers.try_llm_json("test-user", "system", "prompt")
    assert result["ok"] is False
    assert result["generated_by"] == "builtin"
    assert "consent" in (result["note"] or "").lower()
    assert calls == [], "no external request may be made before explicit consent"
    # explicit consent allows the call
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "external_ai_consent": True})
    result = providers.try_llm_json("test-user", "system", "prompt")
    assert result["ok"] is True
    assert result["data"] == {"ok": True}
    assert result["generated_by"] == "openai-compatible:mock-model"
    assert len(calls) == 1
    sent = json.loads(calls[0].content)
    assert sent["model"] == "mock-model"
    assert calls[0].headers["authorization"] == "Bearer sk-consent-test"


def test_openai_provider_failure_modes_fall_back_cleanly(client, app_env, monkeypatch):
    secret = "sk-failure-key-0001"

    def run_with(status=None, exc=None, body=None):
        calls: list[httpx.Request] = []

        def handler(request):
            if exc is not None:
                raise exc
            return httpx.Response(status or 200, json=body or {})

        monkeypatch.setattr(providers, "_client", _fake_client(handler, calls))
        client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock", "api_key": secret, "base_url": "https://mock.example/v1", "external_ai_consent": True})
        res = providers.try_llm_json("test-user", "sys", "prompt")
        assert res["ok"] is False
        assert res["data"] is None
        assert secret not in json.dumps(res)
        return res

    r401 = run_with(status=401, body={"error": "bad key"})
    assert "401" in r401["note"] and "API key" in r401["note"]
    r429 = run_with(status=429, body={})
    assert "429" in r429["note"]
    r500 = run_with(status=500, body={})
    assert "500" in r500["note"]
    rtimeout = run_with(exc=httpx.ReadTimeout("timed out"))
    assert "timed out" in rtimeout["note"].lower()
    rconnect = run_with(exc=httpx.ConnectError("refused"))
    assert "connect" in rconnect["note"].lower()
    rbadjson = run_with(status=200, body={"choices": [{"message": {"content": "not json at all"}}]})
    assert "not valid json" in rbadjson["note"].lower()


def test_test_connection_reports_success_and_failure(client, app_env, monkeypatch):
    calls: list[httpx.Request] = []
    monkeypatch.setattr(providers, "_client", _fake_client(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}), calls))
    client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "mock", "api_key": "sk-test-connection", "base_url": "https://mock.example/v1"})
    res = client.post("/api/settings/ai/test").json()
    # test connection intentionally exercises the provider; it should not need to leak the key
    assert res["ok"] is True
    assert "sk-test-connection" not in json.dumps(res)
    assert "mock" in res["message"]
    assert res.get("cost_notice")

    calls.clear()
    monkeypatch.setattr(providers, "_client", _fake_client(lambda req: httpx.Response(401, json={}), calls))
    res2 = client.post("/api/settings/ai/test").json()
    assert res2["ok"] is False
    assert "401" in res2["message"]


def test_ollama_local_provider_success_and_failure(client, app_env, monkeypatch):
    calls: list[httpx.Request] = []
    handler = lambda req: httpx.Response(200, json={"message": {"content": '{"answer": 1}'}})
    monkeypatch.setattr(providers, "_client", _fake_client(handler, calls))
    r = client.put("/api/settings/ai", json={"provider": "ollama", "model": "llama3.2", "base_url": "http://localhost:11434"})
    assert r.status_code == 200
    ai = r.json()
    assert ai["active_provider"] == "ollama" and ai["uses_llm"] is True and ai["is_external_active"] is False
    result = providers.try_llm_json("test-user", "sys", "prompt")
    assert result["ok"] is True and result["generated_by"] == "ollama:llama3.2"
    assert str(calls[0].url) == "http://localhost:11434/api/chat"
    # no Authorization header for local ollama
    assert "authorization" not in {k.lower() for k in calls[0].headers.keys()}

    # connection failure
    def boom(request):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(providers, "_client", _fake_client(boom, calls))
    res = providers.try_llm_json("test-user", "sys", "prompt")
    assert res["ok"] is False and "ollama" in res["note"].lower()

    # model missing → 404 mapped to a helpful message
    monkeypatch.setattr(providers, "_client", _fake_client(lambda req: httpx.Response(404, json={}), calls))
    res = providers.try_llm_json("test-user", "sys", "prompt")
    assert res["ok"] is False and "ollama pull llama3.2" in res["note"]


def test_ollama_test_connection_lists_models(client, app_env, monkeypatch):
    calls: list[httpx.Request] = []
    monkeypatch.setattr(providers, "_client", _fake_client(lambda req: httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}, {"name": "qwen2.5:7b"}]}) if req.method == "GET" else httpx.Response(200, json={"message": {"content": "OK"}}), calls))
    client.put("/api/settings/ai", json={"provider": "ollama", "model": "llama3.2"})
    res = client.post("/api/settings/ai/test").json()
    assert res["ok"] is True
    assert "llama3.2" in res["message"]
    # model not installed
    client.put("/api/settings/ai", json={"provider": "ollama", "model": "mistral"})
    res2 = client.post("/api/settings/ai/test").json()
    assert res2["ok"] is False and "ollama pull mistral" in res2["message"]


def test_env_api_key_override(client, app_env, monkeypatch):
    monkeypatch.setenv("FUTURIONYX_OPENAI_API_KEY", "sk-from-environment-5555")
    from app.config import get_settings

    get_settings.cache_clear()  # environment changed after app startup in this test
    r = client.put("/api/settings/ai", json={"provider": "openai_compatible", "model": "gpt-4o-mini"})
    assert r.status_code == 200
    ai = r.json()
    assert ai["api_key_set"] is True and ai["api_key_last4"] == "5555"
    assert ai["api_key_source"] == "environment"
    assert "sk-from-environment" not in json.dumps(ai)


def test_extract_json_object_tolerates_fences_and_rejects_garbage():
    assert extract_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json_object('Here: {"a": {"b": 2}} done') == {"a": {"b": 2}}
    with pytest.raises(AIProviderError):
        extract_json_object("no json here")


def test_ai_settings_are_isolated_per_user(client_factory):
    a = client_factory("user-alpha")
    b = client_factory("user-beta")
    put = a.put("/api/settings/ai", json={"provider": "ollama", "model": "alpha-model"})
    assert put.status_code == 200, put.text
    res_a = a.get("/api/settings")
    assert res_a.status_code == 200, res_a.text[:300]
    res_b = b.get("/api/settings")
    assert res_b.status_code == 200, res_b.text[:300]
    assert res_a.json()["ai"]["model"] == "alpha-model", res_a.text[:500]
    assert res_b.json()["ai"]["active_provider"] == "builtin", res_b.text[:500]
    assert res_b.json()["ai"]["model"] is None
