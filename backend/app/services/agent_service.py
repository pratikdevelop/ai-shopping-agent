"""Run shopping research through the existing LangGraph Deep Agent."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from fastapi import FastAPI

from backend.app.schemas.deals import (
    ShoppingDeal,
    SourceEvidence,
    SourceType,
    VerificationStatus,
)
from backend.app.schemas.shopping import ProductSearchRequest
from backend.app.services.deal_extractor import extract_structured_deals
from backend.app.services.page_field_extractor import apply_verified_page_fields

logger = logging.getLogger(__name__)
INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")


class ShoppingAgentError(RuntimeError):
    """Raised when the LangGraph shopping agent cannot produce an answer."""


def build_research_prompt(request: ProductSearchRequest) -> str:
    """Build a complete, self-contained research prompt from validated input."""
    research_date = datetime.now(INDIA_TIMEZONE).date().isoformat()

    details = [
        "You are conducting a real shopping research task, not giving a general product overview.",
        f"CURRENT RESEARCH DATE (India, Asia/Kolkata): {research_date}.",
        "Use this exact date as the Research timestamp in your report. Never reuse a date from memory, prior chats, search snippets, or old reports.",
        "Use live Tavily web search for this request. Inspect relevant product and official retailer pages with read_url_content when accessible.",
        "Do not ask follow-up questions. Use all supplied requirements and complete the research.",
        "Never invent prices, offers, ratings, review counts, seller details, delivery estimates, stock, showroom addresses, phone numbers, or URLs.",
        "Do not claim a retailer, offer, price, stock, or showroom detail is verified unless a current source directly supports it.",
        "A search-result snippet is a discovery lead, not proof of stock, a final checkout price, or a confirmed showroom quotation.",
        "Use direct product-page links where available. Cite a source URL alongside every listed price, offer, seller claim, and local-store claim. A row link is only a source candidate until the page reader actually inspects that URL; never treat a search snippet or the report table itself as proof of a field.",
        "If a value cannot be substantiated, write 'Not verified'. Do not estimate a missing value or fill it from memory.",
        "Do not describe research as comprehensive if any requested retailer or important evidence could not be checked.",
        "Do not start with narration such as 'Now I have comprehensive data'. Return the actual report directly.",
        "",
        "REQUIRED REPORT FORMAT",
        "1. Product overview: exact product, variant, condition, location, budget, and the exact research date above.",
        "2. Retailer comparison: provide a Markdown product table only for concrete matching product listings actually discovered. Include a retailer only when at least one real product listing was found. Never create placeholder rows just to represent preferred retailers, and never copy the user query, category, retailer name, or a generic search description into the exact product/variant field. If no usable listing is found, say so plainly and do not create product rows. Use these exact column headers so the API can safely parse candidate rows: Retailer | Exact product/variant | Listed price | Shipping | Mandatory fees | Unconditional discount | Conditional offers | Seller | Rating/reviews | Delivery/availability | Direct source link. Use 'Not verified' for missing evidence in an otherwise real listing. Do not infer a zero shipping cost or zero fee; write 'Not verified' unless the page explicitly confirms free shipping or no fee.",
        "3. Offer breakdown: separate instant bank discounts, coupons, cashback, exchange bonuses, and EMI offers. State eligibility, validity, and source. Do not subtract conditional benefits from the standard payable price.",
        "4. Local stores: only when requested, list stores in the requested city with official store-locator/product evidence. Clearly distinguish an actual retailer branch from an independent multi-brand shop. Do not claim stock without store-specific confirmation.",
        "5. Recommendations: identify the lowest verified standard payable price and the most trustworthy option only when evidence supports those conclusions. Otherwise say that no winner can yet be verified.",
        "6. Sources: provide direct clickable URLs. Do not cite fabricated or generic search URLs.",
        "",
        "COMPLETION RULES",
        "- Include product comparison rows only for actual product listings discovered by a successful search. If no listings were found or search failed, state the limitation and return zero structured product rows; do not manufacture one row per preferred retailer.",
        "- Include at least one direct source URL for every verified retailer price or offer.",
        "- If live search fails or its results do not support a comparison, state that clearly and return a partial report. Never manufacture a completed comparison.",
        "- Do not use a historical research timestamp. The required timestamp is exactly the current date supplied above.",
        "- Keep the report focused on the requested product. Do not pad it with specifications unless they help establish exact model/variant matching.",
        "",
        "USER REQUIREMENTS",
        f"Product/query: {request.query}",
        f"Country: {request.country}",
        f"Currency: {request.currency}",
        f"Budget: {request.budget_amount if request.budget_amount is not None else 'Not specified'} {request.currency}",
        f"Condition: {request.condition}",
        f"Brand: {request.brand or 'Not specified'}",
        f"Category: {request.category or 'Not specified'}",
        f"City: {request.city or 'Not specified'}",
        f"State: {request.state or 'Not specified'}",
        f"Postal code: {request.postal_code or 'Not specified'}",
        f"Required specifications: {request.specifications or 'Not specified'}",
        f"Preferred retailers: {', '.join(request.preferred_retailers) if request.preferred_retailers else 'Search reputable retailers relevant to this product'}",
        f"Include physical/local stores: {'Yes' if request.include_local_stores else 'No'}",
    ]

    return "\n".join(details)


def _message_content(message: Any) -> Any:
    if isinstance(message, dict):
        return message.get("content")
    return getattr(message, "content", None)


def _message_role(message: Any) -> str:
    if isinstance(message, dict):
        return str(message.get("role") or message.get("type") or "").lower()
    return str(getattr(message, "type", "") or getattr(message, "role", "")).lower()


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                text_value = block.get("text")
                if isinstance(text_value, str):
                    parts.append(text_value)
        return "\n".join(part for part in parts if part).strip()

    return ""


def _extract_final_answer(result: Any) -> str:
    if not isinstance(result, dict):
        raise ShoppingAgentError("The LangGraph agent returned an unexpected response format.")

    messages = result.get("messages")
    if not isinstance(messages, list):
        raise ShoppingAgentError("The LangGraph agent response did not contain a messages list.")

    # Prefer the last assistant/AI message with visible text. Tool-call-only
    # assistant messages are skipped because they are not the final answer.
    for message in reversed(messages):
        if _message_role(message) not in {"ai", "assistant"}:
            continue

        tool_calls = (
            message.get("tool_calls")
            if isinstance(message, dict)
            else getattr(message, "tool_calls", None)
        )
        content = _content_to_text(_message_content(message))
        if content and not tool_calls:
            return content

    raise ShoppingAgentError("The LangGraph agent did not return a final text answer.")


def _tool_result_is_successful(content: str, status: Any, is_error: bool) -> bool:
    """Reject empty, explicitly failed, and empty-result tool responses."""
    if not content.strip() or is_error:
        return False

    status_value = getattr(status, "value", status)
    status_text = str(status_value or "").strip().lower()
    if status_text in {"error", "failed", "failure", "cancelled", "canceled"}:
        return False

    normalized = content.strip().lower()
    if normalized in {"[]", "{}", "null", "none", "no results", "no results found", "0 results"}:
        return False
    if re.match(
        r"^(?:error|exception|failed|failure|tool unavailable|missing (?:api )?key|no api key)\b",
        normalized,
    ):
        return False

    return True


def _observed_tool_activity(result: Any) -> tuple[set[str], set[str]]:
    """Return tool names called and tool names with non-empty result messages."""
    called: set[str] = set()
    returned: set[str] = set()

    if not isinstance(result, dict):
        return called, returned

    for message in result.get("messages", []):
        if isinstance(message, dict):
            tool_calls = message.get("tool_calls") or []
            message_name = message.get("name")
            status = message.get("status")
            is_error = bool(message.get("is_error") or message.get("isError"))
        else:
            tool_calls = getattr(message, "tool_calls", None) or []
            message_name = getattr(message, "name", None)
            status = getattr(message, "status", None)
            is_error = bool(getattr(message, "is_error", False))

        for call in tool_calls:
            if isinstance(call, dict):
                name = call.get("name")
                if not name and isinstance(call.get("function"), dict):
                    name = call["function"].get("name")
            else:
                name = getattr(call, "name", None)
            if isinstance(name, str) and name:
                called.add(name.lower())

        role = _message_role(message)
        if (
            role in {"tool", "tool_result"}
            and isinstance(message_name, str)
            and message_name
        ):
            called.add(message_name.lower())
            content = _content_to_text(_message_content(message))
            if _tool_result_is_successful(content, status, is_error):
                returned.add(message_name.lower())

    return called, returned


def _message_value(message: Any, key: str, default: Any = None) -> Any:
    if isinstance(message, dict):
        return message.get(key, default)
    return getattr(message, key, default)


def _tool_call_arguments(call: Any) -> dict[str, Any]:
    arguments = _message_value(call, "args")
    if not isinstance(arguments, dict):
        arguments = _message_value(call, "arguments")
    if not isinstance(arguments, dict):
        function = _message_value(call, "function")
        arguments = _message_value(function, "arguments") if function is not None else None
    if isinstance(arguments, str):
        try:
            import json

            arguments = json.loads(arguments)
        except (TypeError, ValueError):
            return {}
    return arguments if isinstance(arguments, dict) else {}


def _requested_page_url(arguments: dict[str, Any]) -> str | None:
    """Read the exact URL supplied to the page-reader tool; do not infer it from prose."""
    for key in ("url", "page_url", "target_url", "source_url", "uri"):
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            parts = urlsplit(value.strip())
            if parts.scheme.lower() in {"http", "https"} and parts.netloc:
                return value.strip()

    for value in arguments.values():
        if isinstance(value, dict):
            nested = _requested_page_url(value)
            if nested:
                return nested
    return None


def _normalize_source_url(value: Any) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    hostname = parts.netloc.lower()
    path = parts.path.rstrip("/") or "/"
    # Preserve query parameters because they can identify a particular variant.
    return urlunsplit((parts.scheme.lower(), hostname, path, parts.query, ""))


def _collect_page_read_results(result: Any) -> list[dict[str, str]]:
    """Bind successful read_url_content outputs to the URL passed in that tool call."""
    if not isinstance(result, dict) or not isinstance(result.get("messages"), list):
        return []

    requested_urls: dict[str, str] = {}
    for message in result["messages"]:
        calls = _message_value(message, "tool_calls", []) or []
        for call in calls:
            name = _message_value(call, "name")
            if not name:
                function = _message_value(call, "function")
                name = _message_value(function, "name") if function is not None else None
            if not isinstance(name, str) or not (
                "read_url" in name.lower() or "url_content" in name.lower()
            ):
                continue

            call_id = _message_value(call, "id") or _message_value(call, "tool_call_id")
            page_url = _requested_page_url(_tool_call_arguments(call))
            if isinstance(call_id, str) and call_id and page_url:
                requested_urls[call_id] = page_url

    page_reads: list[dict[str, str]] = []
    for message in result["messages"]:
        if _message_role(message) not in {"tool", "tool_result"}:
            continue

        name = _message_value(message, "name")
        if not isinstance(name, str) or not (
            "read_url" in name.lower() or "url_content" in name.lower()
        ):
            continue

        call_id = _message_value(message, "tool_call_id")
        page_url = requested_urls.get(call_id) if isinstance(call_id, str) else None
        if not page_url:
            # Without the tool-call ID there is no reliable way to prove which URL
            # this output belongs to. Never attach page content by sequence alone.
            continue

        content = _content_to_text(_message_content(message))
        status = _message_value(message, "status")
        is_error = bool(
            _message_value(message, "is_error")
            or _message_value(message, "isError")
        )
        if not _tool_result_is_successful(content, status, is_error):
            continue

        page_reads.append({"url": page_url, "content": content})

    return page_reads


def _attach_page_read_evidence(
    deals: list[ShoppingDeal],
    page_reads: list[dict[str, str]],
    checked_at: datetime,
) -> int:
    """Attach auditable page-read provenance without claiming field-level verification."""
    by_url: dict[str, str] = {}
    for page_read in page_reads:
        normalized = _normalize_source_url(page_read.get("url"))
        content = page_read.get("content", "").strip()
        if normalized and content:
            by_url[normalized] = content

    attached = 0
    for deal in deals:
        normalized_product_url = _normalize_source_url(deal.product_url)
        if not normalized_product_url or normalized_product_url not in by_url:
            continue

        page_content = by_url[normalized_product_url]
        evidence = SourceEvidence(
            source_name=deal.retailer_name,
            source_type=SourceType.RETAILER_PRODUCT_PAGE,
            url=normalized_product_url,
            checked_at=checked_at,
            field_supported=["product_page_content"],
            evidence_summary=(
                "The public product page was successfully read and linked to this exact "
                "product URL. Its content is captured for later field-by-field extraction; "
                "no product, price, seller, rating, offer or availability field is verified yet. "
                "Excerpt: " + page_content[:1200]
            ),
            verification_status=VerificationStatus.PARTIALLY_VERIFIED,
        )
        if not any(
            item.url == evidence.url
            and item.field_supported == evidence.field_supported
            and item.evidence_summary == evidence.evidence_summary
            for item in deal.source_evidence
        ):
            deal.source_evidence.append(evidence)
            attached += 1

    return attached


def _validate_research_answer(answer: str, research_date: str) -> list[str]:
    """Flag obvious gaps that make a purported completed comparison unreliable."""
    warnings: list[str] = []

    has_markdown_table = bool(
        re.search(r"(?m)^\s*\|.*\|\s*$", answer)
        and re.search(r"(?m)^\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*$", answer)
    )
    if not has_markdown_table:
        warnings.append(
            "The final answer does not contain a Markdown retailer-comparison table."
        )

    urls = set(re.findall(r"https?://[^\s)>\]]+", answer, flags=re.IGNORECASE))
    if len(urls) < 2:
        warnings.append(
            "The final answer contains fewer than two direct source URLs. "
            "Retailer prices and offers cannot be independently checked from this response."
        )

    if not re.search(r"(?im)^\s*(?:#{1,6}\s*)?Sources?\s*:?\s*$", answer):
        if not re.search(r"(?im)^\s*(?:#{1,6}\s*)?References?\s*:?\s*$", answer):
            warnings.append("The final answer does not include a dedicated Sources section.")

    timestamp_match = re.search(
        r"(?i)research\s+(?:timestamp|date)[^0-9]{0,30}(\d{4}-\d{2}-\d{2})",
        answer,
    )
    if not timestamp_match:
        warnings.append(
            f"The answer does not state the required research date ({research_date})."
        )
    elif timestamp_match.group(1) != research_date:
        warnings.append(
            f"The answer reports research date {timestamp_match.group(1)}, "
            f"but this search ran on {research_date} (India time)."
        )

    return warnings


async def _get_agent(app: FastAPI) -> Any:
    """Build the graph once per API process, only when a search is requested."""
    agent = getattr(app.state, "shopping_agent", None)
    if agent is not None:
        return agent

    lock = getattr(app.state, "shopping_agent_lock", None)
    if lock is None:
        lock = asyncio.Lock()
        app.state.shopping_agent_lock = lock

    async with lock:
        agent = getattr(app.state, "shopping_agent", None)
        if agent is not None:
            return agent

        try:
            # Import lazily so the FastAPI health endpoint can work even if
            # provider credentials or Fleet MCP tools are not configured yet.
            from agent import graph

            agent = await graph({})
        except Exception as exc:
            logger.exception("Could not initialize the LangGraph shopping agent")
            raise ShoppingAgentError(
                "The shopping agent could not initialize. Check provider credentials, "
                "Fleet MCP configuration, and backend logs."
            ) from exc

        app.state.shopping_agent = agent
        return agent


async def run_shopping_research(
    request: ProductSearchRequest,
    app: FastAPI,
) -> tuple[str, list[str], list[ShoppingDeal]]:
    """Invoke LangGraph and return the answer, warnings and extracted deal candidates."""
    research_date = datetime.now(INDIA_TIMEZONE).date().isoformat()
    agent = await _get_agent(app)
    prompt = build_research_prompt(request)

    try:
        result = await agent.ainvoke(
            {"messages": [{"role": "user", "content": prompt}]}
        )
    except Exception as exc:
        logger.exception("LangGraph shopping research invocation failed")
        raise ShoppingAgentError(
            "The shopping agent failed while researching this request. Check backend logs."
        ) from exc

    answer = _extract_final_answer(result)
    called_tools, returned_tools = _observed_tool_activity(result)
    warnings = _validate_research_answer(answer, research_date)

    tavily_called = any("tavily" in name for name in called_tools)
    tavily_returned = any("tavily" in name for name in returned_tools)
    if not tavily_called:
        warnings.append(
            "No Tavily search tool call was observed in the LangGraph execution. "
            "Treat current prices, offers, and availability as unverified."
        )
    elif not tavily_returned:
        warnings.append(
            "A Tavily tool call was observed, but no non-empty successful Tavily tool result "
            "was found in the LangGraph messages."
        )

    url_reader_called = any(
        "read_url" in name or "url_content" in name for name in called_tools
    )
    url_reader_returned = any(
        "read_url" in name or "url_content" in name for name in returned_tools
    )
    if not url_reader_called:
        warnings.append(
            "No URL-reading tool call was observed. Product-page details may not have been independently inspected."
        )
    elif not url_reader_returned:
        warnings.append(
            "A URL-reading tool call was observed, but no non-empty successful URL-reading result was found."
        )

    if not tavily_returned:
        # Fail closed: an LLM-generated comparison table is not product evidence.
        # Do not turn retailer placeholders into structured listings when live search failed.
        deals = []
        warnings.append(
            "Structured retailer rows were suppressed because no successful, non-empty "
            "Tavily search result was observed. The readable answer is partial and is not "
            "a verified product comparison."
        )
    else:
        try:
            deals = extract_structured_deals(answer, request)
        except Exception:
            logger.exception("Could not safely extract structured deal rows from the agent report")
            deals = []
            warnings.append(
                "The report could not be converted into structured retailer rows. "
                "Review the readable answer; no structured deals are available."
            )

    if deals:
        page_reads = _collect_page_read_results(result)
        checked_at = datetime.now(INDIA_TIMEZONE)
        attached_page_reads = _attach_page_read_evidence(
            deals,
            page_reads,
            checked_at,
        )
        if attached_page_reads:
            warnings.append(
                f"Successfully read page content was attached to {attached_page_reads} matching "
                "product listing(s). The raw page evidence is retained separately from field-level "
                "verification."
            )
        elif url_reader_returned:
            warnings.append(
                "The page reader returned content, but it could not be safely linked to a product "
                "listing by its original tool-call ID and exact URL. No page evidence was attached."
            )

        deals, page_field_warnings, verified_page_fields = apply_verified_page_fields(
            deals,
            page_reads,
            request,
            checked_at,
        )
        warnings.extend(page_field_warnings)
        if verified_page_fields:
            warnings.append(
                f"Verified {verified_page_fields} explicitly labelled product-page field(s) "
                "using deterministic extraction. Missing fields remain unavailable; conditional "
                "offers and final payable price are not inferred."
            )

        warnings.append(
            f"{len(deals)} structured retailer row(s) were extracted from the agent report. "
            "Only fields listed in VERIFIED page evidence have been independently confirmed; "
            "other reported values remain unverified. Standard payable prices and Value Scores "
            "remain unavailable until every required input has verified evidence."
        )
    else:
        warnings.append(
            "No supported retailer rows could be extracted from the comparison table. "
            "The readable report is available, but structured deals are not."
        )

    # Keep warnings unique while preserving their explanatory order.
    warnings = list(dict.fromkeys(warnings))
    if warnings:
        logger.warning(
            "Shopping research returned with evidence-quality warnings: %s",
            warnings,
        )

    return answer, warnings, deals
