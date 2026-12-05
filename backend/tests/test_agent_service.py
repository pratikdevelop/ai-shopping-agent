"""Focused unit tests for the LangGraph research adapter and quality checks."""

import asyncio
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from backend.app.schemas.shopping import ProductSearchRequest
from backend.app.services.agent_service import (
    ShoppingAgentError,
    _extract_final_answer,
    _observed_tool_activity,
    _validate_research_answer,
    build_research_prompt,
    run_shopping_research,
)

INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")


def test_research_prompt_uses_current_india_date_and_request_details() -> None:
    request = ProductSearchRequest(
        query="Apple iPhone 15 128GB",
        budget_amount="80000",
        city="Ujjain",
        state="Madhya Pradesh",
    )

    prompt = build_research_prompt(request)
    current_date = datetime.now(INDIA_TIMEZONE).date().isoformat()

    assert f"CURRENT RESEARCH DATE (India, Asia/Kolkata): {current_date}." in prompt
    assert "Apple iPhone 15 128GB" in prompt
    assert "Ujjain" in prompt
    assert "Madhya Pradesh" in prompt
    assert "Never invent prices" in prompt
    assert "Mandatory fees" in prompt
    assert "Exact product/variant" in prompt
    assert "page reader actually inspects that URL" in prompt


def test_extract_final_answer_skips_tool_call_only_assistant_message() -> None:
    result = {
        "messages": [
            {
                "type": "ai",
                "content": "",
                "tool_calls": [{"name": "tavily_web_search"}],
            },
            {
                "type": "tool",
                "name": "tavily_web_search",
                "content": "Found two retailer pages.",
            },
            {
                "type": "ai",
                "content": [{"type": "text", "text": "Final comparison report"}],
            },
        ]
    }

    assert _extract_final_answer(result) == "Final comparison report"


def test_extract_final_answer_rejects_missing_visible_answer() -> None:
    with pytest.raises(ShoppingAgentError, match="final text answer"):
        _extract_final_answer(
            {
                "messages": [
                    {
                        "type": "ai",
                        "content": "",
                        "tool_calls": [{"name": "tavily_web_search"}],
                    }
                ]
            }
        )


def test_extract_final_answer_rejects_unexpected_result_shape() -> None:
    with pytest.raises(ShoppingAgentError, match="unexpected response format"):
        _extract_final_answer(["not", "a", "mapping"])


def test_observed_tool_activity_distinguishes_calls_from_successful_results() -> None:
    result = {
        "messages": [
            {
                "type": "ai",
                "tool_calls": [
                    {"name": "tavily_web_search"},
                    {"function": {"name": "read_url_content"}},
                ],
            },
            {
                "type": "tool",
                "name": "tavily_web_search",
                "content": "Search results",
            },
            {
                "type": "tool",
                "name": "read_url_content",
                "content": "Page reader failed",
                "status": "error",
                "is_error": True,
            },
        ]
    }

    called, returned = _observed_tool_activity(result)

    assert called == {"tavily_web_search", "read_url_content"}
    assert returned == {"tavily_web_search"}


def test_observed_tool_activity_rejects_error_text_as_a_successful_result() -> None:
    result = {
        "messages": [
            {
                "type": "ai",
                "tool_calls": [{"name": "tavily_web_search"}],
            },
            {
                "type": "tool",
                "name": "tavily_web_search",
                "content": "Error: Tavily API key is missing.",
            },
        ]
    }

    called, returned = _observed_tool_activity(result)

    assert called == {"tavily_web_search"}
    assert returned == set()


def test_research_answer_without_warnings_has_table_sources_and_current_date() -> None:
    answer = """
Research date: 2026-12-02

| Retailer | Price |
|---|---|
| Retailer A | Not verified |

## Sources
https://retailer-a.example/product
https://retailer-b.example/product
"""

    assert _validate_research_answer(answer, "2026-12-02") == []


def test_research_answer_reports_missing_evidence_and_old_date() -> None:
    answer = "Research date: 2026-11-20\nA short answer without sources."

    warnings = _validate_research_answer(answer, "2026-12-02")

    assert any("comparison table" in warning for warning in warnings)
    assert any("fewer than two direct source URLs" in warning for warning in warnings)
    assert any("dedicated Sources section" in warning for warning in warnings)
    assert any("reports research date 2026-11-20" in warning for warning in warnings)


def test_research_answer_warns_when_required_date_is_missing() -> None:
    warnings = _validate_research_answer(
        "A report with no research date or comparison evidence.",
        "2026-12-02",
    )

    assert any("does not state the required research date" in warning for warning in warnings)


def test_research_service_extracts_unverified_deal_candidates_from_report() -> None:
    research_date = datetime.now(INDIA_TIMEZONE).date().isoformat()
    answer = f"""
Research date: {research_date}

| Retailer | Exact product/variant | Listed price | Shipping | Mandatory fees | Unconditional discount | Conditional offers | Seller | Rating/reviews | Delivery/availability | Direct source link |
|---|---|---|---|---|---|---|---|---|---|---|
| Retailer A | Apple iPhone 15 128GB | ₹50,000 | Free | Not verified | ₹2,000 | Eligible bank offer | Retailer A | 4.5/5 (1,200 reviews) | In stock | [Product](https://retailer-a.example/iphone) |
| Retailer B | Apple iPhone 15 128GB | ₹51,000 | Not verified | Not verified | Not verified | Not verified | Retailer B | Not verified | Not verified | https://retailer-b.example/iphone |

## Sources
https://retailer-a.example/iphone
https://retailer-b.example/iphone
"""

    class FakeAgent:
        async def ainvoke(self, _payload):
            return {
                "messages": [
                    {
                        "type": "ai",
                        "content": "",
                        "tool_calls": [{"name": "tavily_web_search"}],
                    },
                    {
                        "type": "tool",
                        "name": "tavily_web_search",
                        "content": "Found retailer product URLs.",
                    },
                    {
                        "type": "ai",
                        "content": "",
                        "tool_calls": [{"name": "read_url_content"}],
                    },
                    {
                        "type": "tool",
                        "name": "read_url_content",
                        "content": "Read the two retailer pages.",
                    },
                    {"type": "ai", "content": answer},
                ]
            }

    app = SimpleNamespace(state=SimpleNamespace(shopping_agent=FakeAgent()))
    request = ProductSearchRequest(query="Apple iPhone 15 128GB")

    returned_answer, warnings, deals = asyncio.run(run_shopping_research(request, app))

    assert returned_answer == answer.strip()
    assert len(deals) == 2
    assert deals[0].retailer_name == "Retailer A"
    assert deals[0].standard_payable_price is None
    assert deals[0].verified_unconditional_discount is None
    assert deals[0].unverified_discount_notes == "₹2,000"
    assert deals[0].availability_status.value == "unknown"
    assert deals[0].source_evidence[0].verification_status.value == "not_verified"
    assert any("remain unverified" in warning for warning in warnings)



def test_research_service_suppresses_rows_when_tavily_search_fails() -> None:
    research_date = datetime.now(INDIA_TIMEZONE).date().isoformat()
    answer = f"""
Research date: {research_date}

| Retailer | Exact product/variant | Listed price | Shipping | Direct source link |
|---|---|---|---|---|
| Amazon India | Find the best laptop under ₹60,000 in India with 16GB RAM and 512GB SSD. | Not verified | Not verified | Not verified |
| Flipkart | Find the best laptop under ₹60,000 in India with 16GB RAM and 512GB SSD. | Not verified | Not verified | Not verified |
"""

    class FakeAgent:
        async def ainvoke(self, _payload):
            return {
                "messages": [
                    {
                        "type": "ai",
                        "content": "",
                        "tool_calls": [{"name": "tavily_web_search"}],
                    },
                    {
                        "type": "tool",
                        "name": "tavily_web_search",
                        "content": "Error: Tavily search is unavailable.",
                        "status": "error",
                        "is_error": True,
                    },
                    {"type": "ai", "content": answer},
                ]
            }

    app = SimpleNamespace(state=SimpleNamespace(shopping_agent=FakeAgent()))
    request = ProductSearchRequest(
        query="Find the best laptop under ₹60,000 in India with 16GB RAM and 512GB SSD."
    )

    returned_answer, warnings, deals = asyncio.run(run_shopping_research(request, app))

    assert returned_answer == answer.strip()
    assert deals == []
    assert any("no non-empty successful Tavily" in warning for warning in warnings)
    assert any("rows were suppressed" in warning for warning in warnings)
