"""API contract tests for the LangGraph-backed shopping endpoints."""
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from backend.app.schemas.deals import ProductIdentity, ShoppingDeal

from backend.app.api.routes import shopping as shopping_routes
from backend.app.main import app
from backend.app.services.agent_service import ShoppingAgentError
from backend.app.core.config import get_cors_origins

client = TestClient(app)


def _mock_research(monkeypatch, *, answer: str = "Research report", warnings=None, deals=None):
    async def fake_run_shopping_research(_payload, _app):
        return answer, list(warnings or []), list(deals or [])

    monkeypatch.setattr(
        shopping_routes,
        "run_shopping_research",
        fake_run_shopping_research,
    )


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"] == "AI Shopping & Deal-Finder API"


def test_create_search_returns_completed_langgraph_response(monkeypatch) -> None:
    _mock_research(monkeypatch, answer="Verified research report")

    response = client.post(
        "/api/v1/shopping/search",
        json={
            "query": "Apple iPhone 15 128GB",
            "budget_amount": "80000",
            "city": "Ujjain",
            "state": "Madhya Pradesh",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["mode"] == "langgraph"
    assert body["answer"] == "Verified research report"
    assert body["warnings"] == []
    assert body["deals"] == []
    assert body["completed_at"] is not None


def test_search_with_evidence_warnings_returns_partial(monkeypatch) -> None:
    warnings = ["No direct product-page URL was returned."]
    _mock_research(monkeypatch, warnings=warnings)

    response = client.post(
        "/api/v1/shopping/search",
        json={"query": "Apple iPhone 15 128GB"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "partial"
    assert body["mode"] == "langgraph"
    assert body["warnings"] == warnings
    assert "Review the evidence warnings" in body["message"]


def test_agent_initialization_or_execution_error_returns_failed_status(monkeypatch) -> None:
    async def fail_research(_payload, _app):
        raise ShoppingAgentError("Sensitive provider detail must not be returned.")

    monkeypatch.setattr(
        shopping_routes,
        "run_shopping_research",
        fail_research,
    )

    response = client.post(
        "/api/v1/shopping/search",
        json={"query": "Apple iPhone 15 128GB"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "failed"
    assert body["mode"] == "langgraph"
    assert body["answer"] is None
    assert body["warnings"]
    assert "Sensitive provider detail" not in body["message"]


def test_local_search_requires_location() -> None:
    response = client.post(
        "/api/v1/shopping/search",
        json={"query": "Apple iPhone 15", "include_local_stores": True},
    )

    assert response.status_code == 422


def test_search_status_and_deals_are_retrievable(monkeypatch) -> None:
    _mock_research(monkeypatch, answer="Research report")

    created = client.post(
        "/api/v1/shopping/search",
        json={"query": "Apple iPhone 15 128GB"},
    )
    assert created.status_code == 200
    search_id = created.json()["search_id"]

    status_response = client.get(f"/api/v1/shopping/search/{search_id}")
    deals_response = client.get(f"/api/v1/shopping/search/{search_id}/deals")

    assert status_response.status_code == 200
    assert status_response.json()["status"] == "completed"
    assert status_response.json()["mode"] == "langgraph"
    assert deals_response.status_code == 200
    assert deals_response.json()["deals"] == []
    assert deals_response.json()["mode"] == "langgraph"
    assert deals_response.json()["answer"] == "Research report"


def test_structured_deals_are_returned_by_search_and_deals_endpoints(monkeypatch) -> None:
    deal = ShoppingDeal(
        product_identity=ProductIdentity(canonical_name="Apple iPhone 15 128GB"),
        retailer_name="Retailer A",
        checked_at=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
    )
    _mock_research(monkeypatch, answer="Research report", deals=[deal])

    created = client.post(
        "/api/v1/shopping/search",
        json={"query": "Apple iPhone 15 128GB"},
    )

    assert created.status_code == 200
    body = created.json()
    assert len(body["deals"]) == 1
    assert body["deals"][0]["retailer_name"] == "Retailer A"
    assert body["deals"][0]["standard_payable_price"] is None

    search_id = body["search_id"]
    deals_response = client.get(f"/api/v1/shopping/search/{search_id}/deals")

    assert deals_response.status_code == 200
    assert len(deals_response.json()["deals"]) == 1
    assert deals_response.json()["deals"][0]["retailer_name"] == "Retailer A"


def test_unknown_search_returns_machine_readable_error() -> None:
    response = client.get(
        "/api/v1/shopping/search/00000000-0000-0000-0000-000000000000"
    )

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "SEARCH_NOT_FOUND"


def test_invalid_search_payload_is_rejected() -> None:
    response = client.post(
        "/api/v1/shopping/search",
        json={"query": "no", "unexpected": "field"},
    )

    assert response.status_code == 422




def test_backend_root_returns_service_information() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"] == "AI Shopping & Deal-Finder API"
    assert response.json()["health"] == "/api/health"


def test_cors_origins_parse_configured_frontend_and_local_hosts(monkeypatch) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://ai-shopping-agent-tan.vercel.app,http://localhost:4200",
    )

    assert get_cors_origins() == [
        "https://ai-shopping-agent-tan.vercel.app",
        "http://localhost:4200",
    ]
