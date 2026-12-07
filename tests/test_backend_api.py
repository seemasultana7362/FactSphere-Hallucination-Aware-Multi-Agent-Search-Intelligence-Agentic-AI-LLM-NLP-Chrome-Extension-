"""Comprehensive backend automated test suite for FactSphere 2.0."""

from __future__ import annotations

import json
import pytest

from backend.app import create_app
from backend.config import Settings
from backend.services.history_service import HistoryService
from backend.utils.security import redact_secrets


class FakeSearchService:
    """Deterministic SearchService test double returning controlled evidence."""

    def __init__(self, items=None, should_fail: bool = False):
        self.items = items if items is not None else []
        self.should_fail = should_fail
        self.queries: list[str] = []

    def search_all(self, query: str, **_kwargs):
        self.queries.append(query)
        if self.should_fail:
            raise RuntimeError("Simulated search provider outage")
        return list(self.items)

    def search_duckduckgo(self, query: str, **_kwargs):
        return self.search_all(query)


def _sample_evidence():
    return [
        {
            "provider": "Wikipedia",
            "source": "Wikipedia",
            "title": "Water boiling point — Wikipedia",
            "url": "https://en.wikipedia.org/wiki/Boiling_point",
            "domain": "en.wikipedia.org",
            "snippet": "At standard atmospheric pressure (1 atm), pure water boils at 100 degrees Celsius (212 degrees Fahrenheit).",
        },
        {
            "provider": "DuckDuckGo",
            "source": "DuckDuckGo",
            "title": "NIST Chemistry WebBook — Water",
            "url": "https://webbook.nist.gov/water",
            "domain": "webbook.nist.gov",
            "snippet": "Standard boiling point of water is 100 °C at 101.325 kPa atmospheric pressure.",
        },
        # Duplicate URL should be deduplicated by Cleaning Agent
        {
            "provider": "Bing",
            "source": "Bing",
            "title": "Water boiling point — Wikipedia",
            "url": "https://en.wikipedia.org/wiki/Boiling_point/",
            "domain": "en.wikipedia.org",
            "snippet": "At standard atmospheric pressure (1 atm), pure water boils at 100 degrees Celsius (212 degrees Fahrenheit).",
        },
    ]


def _make_settings(**overrides) -> Settings:
    defaults = dict(
        app_env="development",
        groq_api_key="test-key-placeholder",
        database_url=":memory:",
        history_enabled=True,
        rate_limit_per_minute=30,
        max_content_length_bytes=200_000,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _make_llm_router(reasoning_payload: dict | str, verdict_payload: dict | str, claims_payload: dict | None = None):
    def _llm(model: str, system: str, user: str, as_json: bool = True) -> str:
        if "claim extraction" in system.lower():
            data = claims_payload or {
                "claims": [
                    "Pure water boils at 100 degrees Celsius at sea level.",
                    "Mount Everest is 8,848.86 meters tall.",
                ]
            }
            return json.dumps(data)
        if "agent 4" in system.lower() or "verdict agent" in system.lower():
            return verdict_payload if isinstance(verdict_payload, str) else json.dumps(verdict_payload)
        if "agent 3" in system.lower() or "reasoning agent" in system.lower():
            return reasoning_payload if isinstance(reasoning_payload, str) else json.dumps(reasoning_payload)
        return verdict_payload if isinstance(verdict_payload, str) else json.dumps(verdict_payload)

    return _llm


# ── 1. Health & Models Endpoints ────────────────────────────────────────────


def test_health_endpoint_ok():
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(),
        history_service=HistoryService(":memory:"),
        llm_call=_make_llm_router({}, {}),
    )
    client = app.test_client()
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["status"] == "ok"
    assert data["groq_configured"] is True
    assert "version" in data
    # Security headers attached
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"


def test_models_endpoints_preserved():
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(),
        history_service=HistoryService(":memory:"),
        llm_call=_make_llm_router({}, {}),
    )
    client = app.test_client()
    for path in ("/api/models", "/models"):
        resp = client.get(path)
        assert resp.status_code == 200
        data = resp.get_json()
        assert "openai/gpt-oss-120b" in data["models"]


# ── 2. Claim Verification (Supported + Deduplication + Real URL Grounding) ──


def test_verify_claim_supported_and_grounded():
    llm = _make_llm_router(
        reasoning_payload={
            "source_analyses": [
                {"source_id": 1, "stance": "SUPPORTS", "note": "NIST confirms 100 C boiling point."},
                {"source_id": 2, "stance": "SUPPORTS", "note": "Wikipedia confirms 100 C at 1 atm."},
                # Attempted hallucinated source_id=99 must be dropped
                {"source_id": 99, "stance": "SUPPORTS", "note": "Invented source"},
            ],
            "contradictions": [],
            "missing_context": [],
            "temporal_notes": "",
            "reasoning_summary": "Both institutional and reference sources confirm water boils at 100 C at 1 atm.",
        },
        verdict_payload={
            "verdict": "SUPPORTED",
            "confidence": 92,
            "explanation": "Independent scientific and encyclopedia sources confirm pure water boils at 100°C at standard atmospheric pressure.",
        },
    )
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=llm,
    )
    client = app.test_client()
    resp = client.post(
        "/api/verify/claim",
        json={"claim": "Pure water boils at 100 degrees Celsius at standard atmospheric pressure."},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["verdict"] == "SUPPORTED"
    assert data["confidence"] == 92
    # Duplicate Wikipedia URL removed -> exactly 2 real sources
    assert len(data["sources"]) == 2
    assert len(data["supporting_evidence"]) == 2
    assert len(data["contradicting_evidence"]) == 0
    assert data["agents"] == {
        "perception": "completed",
        "cleaning": "completed",
        "reasoning": "completed",
        "verdict": "completed",
    }
    assert all(s["url"].startswith("https://") for s in data["sources"])

    # Stored in history & retrievable by ID
    vid = data["verification_id"]
    rec_resp = client.get(f"/api/verification/{vid}")
    assert rec_resp.status_code == 200
    assert rec_resp.get_json()["verification_id"] == vid


# ── 3. Selected-Text Verification ───────────────────────────────────────────


def test_verify_selected_text():
    llm = _make_llm_router(
        reasoning_payload={
            "source_analyses": [
                {"source_id": 1, "stance": "SUPPORTS", "note": "Matches NIST boiling point."},
                {"source_id": 2, "stance": "SUPPORTS", "note": "Matches Wikipedia boiling point."},
            ],
            "contradictions": [],
            "missing_context": [],
            "temporal_notes": "",
            "reasoning_summary": "Selected passage accurately states water's standard boiling point.",
        },
        verdict_payload={
            "verdict": "SUPPORTED",
            "confidence": 88,
            "explanation": "The selected statement is confirmed by NIST and Wikipedia.",
        },
    )
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=llm,
    )
    client = app.test_client()
    resp = client.post(
        "/api/verify/selected",
        json={
            "selected_text": "Water boils at 100 degrees Celsius at sea level.",
            "page_url": "https://example.org/science-blog",
            "page_title": "Everyday Physics",
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["mode"] == "selected"
    assert data["verdict"] == "SUPPORTED"
    assert data["page_url"] == "https://example.org/science-blog"


# ── 4. Full-Page Verification ───────────────────────────────────────────────


def test_verify_full_page():
    llm = _make_llm_router(
        reasoning_payload={
            "source_analyses": [
                {"source_id": 1, "stance": "SUPPORTS", "note": "Confirmed."},
                {"source_id": 2, "stance": "SUPPORTS", "note": "Confirmed."},
            ],
            "contradictions": [],
            "missing_context": [],
            "temporal_notes": "",
            "reasoning_summary": "Sources corroborate the extracted claim.",
        },
        verdict_payload={
            "verdict": "SUPPORTED",
            "confidence": 85,
            "explanation": "Verified against independent reference sources.",
        },
    )
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=llm,
    )
    client = app.test_client()
    resp = client.post(
        "/api/verify/page",
        json={
            "title": "Science Facts Article",
            "url": "https://news.example.com/science-facts",
            "content": (
                "Pure water boils at 100 degrees Celsius at sea level according to standard physics. "
                "Meanwhile, Mount Everest stands at 8,848.86 meters above sea level following the 2020 joint survey."
            ),
            "max_claims": 2,
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["mode"] == "page"
    assert data["verdict"] == "SUPPORTED"
    assert len(data["claims"]) == 2
    assert data["summary_counts"]["SUPPORTED"] == 2


# ── 5. Invalid Input, Empty Claims, Oversized Content, SSRF Guard ───────────


def test_empty_and_invalid_inputs():
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(),
        history_service=HistoryService(":memory:"),
        llm_call=_make_llm_router({}, {}),
    )
    client = app.test_client()

    # Empty claim
    r1 = client.post("/api/verify/claim", json={"claim": "   "})
    assert r1.status_code == 400
    assert r1.get_json()["success"] is False

    # Non-JSON body
    r2 = client.post("/api/verify/claim", data="not-json", content_type="text/plain")
    assert r2.status_code == 400

    # Unsupported model
    r3 = client.post("/api/verify/claim", json={"claim": "Earth orbits the Sun.", "model": "nonexistent-model"})
    assert r3.status_code == 400

    # Unsafe javascript: or private SSRF URL rejected on claim endpoint
    r4 = client.post(
        "/api/verify/claim",
        json={"claim": "Earth orbits the Sun.", "page_url": "http://127.0.0.1:8080/internal"},
    )
    assert r4.status_code == 400

    r5 = client.post(
        "/api/verify/claim",
        json={"claim": "Earth orbits the Sun.", "page_url": "javascript:alert(1)"},
    )
    assert r5.status_code == 400


def test_oversized_content_rejected():
    app = create_app(
        settings=_make_settings(max_claim_chars=100, max_page_chars=500, max_content_length_bytes=2000),
        search_service=FakeSearchService(),
        history_service=HistoryService(":memory:"),
        llm_call=_make_llm_router({}, {}),
    )
    client = app.test_client()

    r1 = client.post("/api/verify/claim", json={"claim": "A" * 150})
    assert r1.status_code == 413

    r2 = client.post("/api/verify/page", json={"title": "Big", "content": "B" * 3000})
    assert r2.status_code == 413


# ── 6. Missing API Keys ─────────────────────────────────────────────────────


def test_missing_groq_api_key_returns_503():
    app = create_app(
        settings=_make_settings(groq_api_key=""),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=None,
    )
    client = app.test_client()

    health = client.get("/api/health").get_json()
    assert health["groq_configured"] is False

    resp = client.post("/api/verify/claim", json={"claim": "The Moon orbits Earth."})
    assert resp.status_code == 503
    assert "GROQ_API_KEY" in resp.get_json()["error"]


# ── 7. Missing Evidence -> Strictly UNVERIFIED ──────────────────────────────


def test_missing_evidence_always_returns_unverified():
    # Even if an LLM tried to hallucinate SUPPORTED, VerdictAgent must enforce UNVERIFIED
    llm = _make_llm_router(
        reasoning_payload={},
        verdict_payload={"verdict": "SUPPORTED", "confidence": 99, "explanation": "Guessing."},
    )
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService([]),
        history_service=HistoryService(":memory:"),
        llm_call=llm,
    )
    client = app.test_client()
    resp = client.post("/api/verify/claim", json={"claim": "Zorpian crystals emit blue light in 2029."})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["verdict"] == "UNVERIFIED"
    assert data["sources"] == []
    assert data["confidence"] <= 30


# ── 8. Contradictory & Mixed Evidence ───────────────────────────────────────


def test_contradictory_and_mixed_evidence():
    # Pure contradiction
    llm_con = _make_llm_router(
        reasoning_payload={
            "source_analyses": [
                {"source_id": 1, "stance": "CONTRADICTS", "note": "Boiling point is 100 C, not 50 C."},
                {"source_id": 2, "stance": "CONTRADICTS", "note": "Refutes 50 C claim."},
            ],
            "contradictions": ["Claim says 50 C, but evidence shows 100 C at 1 atm."],
            "missing_context": [],
            "temporal_notes": "",
            "reasoning_summary": "All sources contradict the claim that water boils at 50 C at sea level.",
        },
        verdict_payload={
            "verdict": "CONTRADICTED",
            "confidence": 94,
            "explanation": "Pure water boils at 100°C at standard atmospheric pressure, not 50°C.",
        },
    )
    app_con = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=llm_con,
    )
    res_con = app_con.test_client().post(
        "/api/verify/claim",
        json={"claim": "Pure water boils at 50 degrees Celsius at sea level."},
    ).get_json()
    assert res_con["verdict"] == "CONTRADICTED"
    assert len(res_con["contradicting_evidence"]) == 2
    assert len(res_con["supporting_evidence"]) == 0

    # Conflicting sources -> VerdictAgent guardrail prevents hiding conflict as pure SUPPORTED
    llm_mix = _make_llm_router(
        reasoning_payload={
            "source_analyses": [
                {"source_id": 1, "stance": "SUPPORTS", "note": "Supports part of statement."},
                {"source_id": 2, "stance": "CONTRADICTS", "note": "Contradicts another part."},
            ],
            "contradictions": ["Sources disagree."],
            "missing_context": [],
            "temporal_notes": "",
            "reasoning_summary": "Evidence is split between supporting and contradicting sources.",
        },
        verdict_payload={
            "verdict": "SUPPORTED",  # Guardrail should downgrade to MIXED!
            "confidence": 85,
            "explanation": "Conflicting evidence found.",
        },
    )
    app_mix = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=llm_mix,
    )
    res_mix = app_mix.test_client().post(
        "/api/verify/claim",
        json={"claim": "Water boils at 100 C everywhere regardless of altitude."},
    ).get_json()
    assert res_mix["verdict"] == "MIXED"
    assert len(res_mix["supporting_evidence"]) == 1
    assert len(res_mix["contradicting_evidence"]) == 1


# ── 9. Malformed AI JSON Responses & Upstream API Failures ──────────────────


def test_malformed_llm_response_handled_gracefully():
    llm_bad = _make_llm_router(
        reasoning_payload="NOT VALID JSON {{{{",
        verdict_payload="ALSO NOT JSON",
    )
    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(_sample_evidence()),
        history_service=HistoryService(":memory:"),
        llm_call=llm_bad,
    )
    resp = app.test_client().post(
        "/api/verify/claim",
        json={"claim": "Pure water boils at 100 degrees Celsius."},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["verdict"] == "UNVERIFIED"
    assert data["agents"]["reasoning"] == "fallback"
    assert len(data["sources"]) == 2


def test_upstream_search_and_llm_failures_never_crash():
    def _failing_llm(*_args, **_kwargs):
        raise RuntimeError("Groq 502 Bad Gateway with key gsk_1234567890abcdef")

    app = create_app(
        settings=_make_settings(),
        search_service=FakeSearchService(should_fail=True),
        history_service=HistoryService(":memory:"),
        llm_call=_failing_llm,
    )
    resp = app.test_client().post(
        "/api/verify/claim",
        json={"claim": "The Eiffel Tower is in Paris."},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["verdict"] == "UNVERIFIED"
    assert data["agents"]["perception"] == "failed"
    assert "gsk_" not in json.dumps(data)


# ── 10. History CRUD, Rate Limiting, CORS & Secret Redaction ────────────────


def test_history_crud_and_rate_limiting():
    llm = _make_llm_router(
        reasoning_payload={
            "source_analyses": [{"source_id": 1, "stance": "SUPPORTS", "note": "OK"}],
            "contradictions": [],
            "missing_context": [],
            "temporal_notes": "",
            "reasoning_summary": "Supported.",
        },
        verdict_payload={"verdict": "SUPPORTED", "confidence": 80, "explanation": "Confirmed."},
    )
    app = create_app(
        settings=_make_settings(rate_limit_per_minute=2),
        search_service=FakeSearchService(_sample_evidence()[:1]),
        history_service=HistoryService(":memory:"),
        llm_call=llm,
    )
    client = app.test_client()

    r1 = client.post("/api/verify/claim", json={"claim": "Water boils at 100 degrees Celsius."})
    assert r1.status_code == 200
    vid1 = r1.get_json()["verification_id"]

    r2 = client.post("/api/verify/claim", json={"claim": "Water freezes at 0 degrees Celsius."})
    assert r2.status_code == 200

    # 3rd request within window hits rate limit (429)
    r3 = client.post("/api/verify/claim", json={"claim": "Another claim hitting limit."})
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers

    # List history
    hist = client.get("/api/history").get_json()
    assert hist["count"] == 2

    # Delete one item
    del_one = client.delete(f"/api/history/{vid1}")
    assert del_one.status_code == 200
    assert client.get(f"/api/verification/{vid1}").status_code == 404

    # Clear all
    del_all = client.delete("/api/history")
    assert del_all.status_code == 200
    assert client.get("/api/history").get_json()["count"] == 0


def test_cors_allows_chrome_extension_and_redacts_secrets():
    app = create_app(
        settings=_make_settings(app_env="production"),
        search_service=FakeSearchService(),
        history_service=HistoryService(":memory:"),
        llm_call=_make_llm_router({}, {}),
    )
    client = app.test_client()

    # Valid 32-char Chrome extension ID (letters a-p only)
    ext_origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
    resp_ok = client.get("/api/health", headers={"Origin": ext_origin})
    assert resp_ok.status_code == 200
    assert resp_ok.headers.get("Access-Control-Allow-Origin") == ext_origin

    resp_blocked = client.get("/api/health", headers={"Origin": "https://evil-site.example"})
    assert resp_blocked.status_code == 403

    # Same-origin request from the hosted web UI must be allowed in production
    resp_same = client.get(
        "/api/health",
        headers={
            "Host": "factsphere-api-lblm.onrender.com",
            "Origin": "https://factsphere-api-lblm.onrender.com",
        },
    )
    assert resp_same.status_code == 200

    redacted = redact_secrets("Error with key gsk_SuperSecretKeyValue123456 and AIzaSyD12345678901234567890")
    assert "gsk_" not in redacted
    assert "AIza" not in redacted
