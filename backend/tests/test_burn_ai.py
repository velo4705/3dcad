"""Checks for the optional AI second opinion on hand burns."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.providers.burn_ai import (
    analyse_burn,
    compare_with_manual,
    parse_ai_response,
    provider_status,
)

REPLY = (
    '```json\n{"severity": "severe", "burn_degree": "third", "confidence": 1.4, '
    '"findings": "charred black centre with pale eschar", '
    '"notable_colours": ["red", "white", 7]}\n```'
)


def test_provider_status_reports_configuration() -> None:
    off = provider_status(Settings(ai_vision_model=None))
    assert off["configured"] is False
    assert "AI_VISION_MODEL" in off["note"]

    on = provider_status(
        Settings(ai_vision_model="medgemma-4b", ai_vision_base_url="http://host/v1")
    )
    assert on["configured"] is True
    assert on["model"] == "medgemma-4b"
    assert on["base_url"] == "http://host/v1"
    assert on["mode"] == "ai"
    assert "not a validated burn assessment" in on["basis"]


def test_provider_status_flags_localhost_on_a_hosted_deployment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = Settings(ai_vision_model="medgemma-4b")
    monkeypatch.delenv("VERCEL", raising=False)
    assert provider_status(config)["configured"] is True

    monkeypatch.setenv("VERCEL", "1")
    hosted = provider_status(config)
    assert hosted["configured"] is False
    assert hosted["endpoint_reachable_from_deployment"] is False
    assert "localhost" in hosted["note"]

    public = provider_status(
        Settings(ai_vision_model="medgemma-4b", ai_vision_base_url="https://models.example/v1")
    )
    assert public["configured"] is True


def test_parse_ai_response_accepts_fenced_json_and_clamps() -> None:
    parsed = parse_ai_response(REPLY)
    assert parsed["severity"] == "severe"
    assert parsed["burn_degree"] == "third"
    assert parsed["confidence"] == 0.8  # capped: a 4B model is not near-certain
    assert parsed["findings"] == "charred black centre with pale eschar"
    assert parsed["notable_colours"] == ["red", "white", "7"]


def test_parse_ai_response_rejects_unknown_severity() -> None:
    with pytest.raises(ValueError, match="invalid severity"):
        parse_ai_response('{"severity": "catastrophic"}')
    with pytest.raises(ValueError):
        parse_ai_response("not json at all")
    # An unknown degree is reported as indeterminate, never invented.
    assert parse_ai_response('{"severity": "mild", "burn_degree": "fourth"}')[
        "burn_degree"
    ] == "indeterminate"
    # Consistency guardrails on the model's own evidence.
    assert parse_ai_response(
        '{"severity": "none", "burn_degree": "third", "findings": "charred"}'
    )["burn_degree"] == "indeterminate"
    assert parse_ai_response(
        '{"severity": "severe", "burn_degree": "third", "findings": "deep red only"}'
    )["burn_degree"] == "second"
    assert parse_ai_response(
        '{"severity": "moderate", "burn_degree": "second", "findings": "red area"}'
    )["burn_degree"] == "indeterminate"


def test_compare_with_manual_positions_the_bands() -> None:
    assert compare_with_manual("moderate", "moderate") == "agrees"
    assert compare_with_manual("severe", "mild") == "higher"
    assert compare_with_manual("mild", "severe") == "lower"
    assert compare_with_manual("mild", None) == "no-manual-result"


class FakeCompletions:
    def __init__(self, calls: list[dict]) -> None:
        self.calls = calls

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=REPLY))]
        )


class FakeClient:
    def __init__(self, calls: list[dict]) -> None:
        self.chat = SimpleNamespace(completions=FakeCompletions(calls))


def _fake_openai(client_kwargs: list[dict], calls: list[dict]):
    def fake(**kwargs: object) -> FakeClient:
        client_kwargs.append(kwargs)
        return FakeClient(calls)

    return fake


def test_analyse_burn_uses_the_configured_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    client_kwargs: list[dict] = []
    calls: list[dict] = []
    monkeypatch.setattr("openai.OpenAI", _fake_openai(client_kwargs, calls))
    result = analyse_burn(
        b"\xff\xd8fake-jpeg",
        "image/jpeg",
        {"severity": "moderate", "roi_ratio": 0.11, "skin_rgb": [200, 130, 110]},
        Settings(ai_vision_model="medgemma-4b", ai_vision_base_url="http://gpu-box:8000/v1"),
    )

    assert client_kwargs[0]["base_url"] == "http://gpu-box:8000/v1"
    assert calls[0]["model"] == "medgemma-4b"
    assert calls[0]["temperature"] == 0
    content = calls[0]["messages"][1]["content"]
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert result["severity"] == "severe"
    assert result["agreement"] == "higher"
    assert result["manual_severity"] == "moderate"
    assert result["model"] == "medgemma-4b"


def test_analyse_burn_requires_a_model() -> None:
    with pytest.raises(RuntimeError, match="AI_VISION_MODEL"):
        analyse_burn(b"x", "image/jpeg", {}, Settings(ai_vision_model=None))


def test_ai_routes_report_status_and_map_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)
    status = client.get("/api/v1/photogrammetry/burn/ai/status")
    assert status.status_code == 200
    assert status.json()["mode"] == "ai"

    def unavailable(*_args: object, **_kwargs: object) -> dict:
        raise RuntimeError("AI mode is not configured: set AI_VISION_MODEL")

    monkeypatch.setattr("app.api.routes.photogrammetry.analyse_burn", unavailable)
    response = client.post(
        "/api/v1/photogrammetry/burn/ai/analysis",
        files={"file": ("hand.jpg", b"\xff\xd8fake", "image/jpeg")},
    )
    assert response.status_code == 503
    assert "AI_VISION_MODEL" in response.json()["detail"]

    monkeypatch.setattr(
        "app.api.routes.photogrammetry.analyse_burn",
        lambda *_args, **_kwargs: {"mode": "ai", "severity": "moderate"},
    )
    ok = client.post(
        "/api/v1/photogrammetry/burn/ai/analysis",
        files={"file": ("hand.jpg", b"\xff\xd8fake", "image/jpeg")},
        data={"manual_json": '{"severity": "moderate"}'},
    )
    assert ok.status_code == 200
    assert ok.json()["severity"] == "moderate"

    bad = client.post(
        "/api/v1/photogrammetry/burn/ai/analysis",
        files={"file": ("notes.txt", b"text", "text/plain")},
    )
    assert bad.status_code == 400


def test_analyse_burn_unloads_a_local_model(monkeypatch: pytest.MonkeyPatch) -> None:
    posts: list[dict] = []
    monkeypatch.setattr("openai.OpenAI", _fake_openai([], []))
    monkeypatch.setattr(
        "httpx.post",
        lambda url, **kwargs: posts.append({"url": url, **kwargs}),
    )

    analyse_burn(b"x", "image/jpeg", {}, Settings(ai_vision_model="medgemma:latest"))
    assert posts and posts[0]["url"] == "http://127.0.0.1:11434/api/generate"
    assert posts[0]["json"] == {"model": "medgemma:latest", "keep_alive": 0}

    posts.clear()
    analyse_burn(
        b"x",
        "image/jpeg",
        {},
        Settings(ai_vision_model="m", ai_vision_base_url="https://models.example/v1"),
    )
    assert posts == []


def test_release_sam_drops_the_cached_predictor() -> None:
    from app.convert import ai_segment

    ai_segment._predictor = object()
    ai_segment.release_sam()
    assert ai_segment._predictor is None
