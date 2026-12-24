import pytest
from fastapi.testclient import TestClient
import httpx
import backend.app as app_module

client = TestClient(app_module.app)



@pytest.fixture(autouse=True)
def skip_auth_and_rate_limit():
    app_module.app.dependency_overrides[app_module.require_api_key] = lambda: True
    app_module.app.dependency_overrides[app_module.limiter.requested] = lambda: True
    yield
    app_module.app.dependency_overrides.clear()

class FakeResponse:
    def __init__(self, status_code, payload, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.text = str(payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("POST", "https://example.com")
            resp = httpx.Response(self.status_code, request=req)
            raise httpx.HTTPStatusError("err", request=req, response=resp)

    def json(self):
        return self._payload


def test_invalid_model_returns_400():
    resp = client.post(
        "/v1/chat/completions",
        json={"model": "nope", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert resp.status_code == 400


def test_auto_falls_back_on_429(monkeypatch):
    calls = []

    async def fake_post(url, headers=None, json=None):
        calls.append(url)
        if "generativelanguage" in url:
            return FakeResponse(429, {"error": "rate limit"})
        return FakeResponse(200, {"choices": [{"message": {"content": "ok"}}], "usage": {"completion_tokens": 1}})

    monkeypatch.setitem(app_module.models["gemini"], "API", "test-key")
    monkeypatch.setitem(app_module.models["groq"], "API", "test-key")
    monkeypatch.setattr(app_module.client, "post", fake_post)

    resp = client.post(
        "/v1/chat/completions",
        json={"model": "auto", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert resp.status_code == 200
    assert len(calls) == 2
    assert resp.headers["X-Routed-Provider"] == "groq"
    assert resp.headers["X-Fallback-Used"] == "true"


def test_all_upstreams_fail_returns_502(monkeypatch):
    async def fake_post(url, headers=None, json=None):
        return FakeResponse(503, {"error": "down"})

    monkeypatch.setitem(app_module.models["gemini"], "API", "test-key")
    monkeypatch.setitem(app_module.models["groq"], "API", "test-key")
    monkeypatch.setattr(app_module.client, "post", fake_post)

    resp = client.post(
        "/v1/chat/completions",
        json={"model": "gemini", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert resp.status_code == 502
