"""Conservative parser for retailer rows in the agent's Markdown report."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Callable

from pydantic import ValidationError

from backend.app.schemas.deals import (
    Offer,
    OfferType,
    ProductIdentity,
    ShoppingDeal,
    SourceEvidence,
    SourceType,
    VerificationStatus,
)
from backend.app.schemas.shopping import ProductSearchRequest


_MISSING_VALUES = {
    "",
    "-",
    "—",
    "–",
    "n/a",
    "na",
    "not available",
    "not verified",
    "unknown",
    "not listed",
    "none",
}


def _split_markdown_row(line: str) -> list[str]:
    value = line.strip()
    if value.startswith("|"):
        value = value[1:]
    if value.endswith("|"):
        value = value[:-1]
    return [cell.strip().replace(r"\|", "|") for cell in re.split(r"(?<!\\)\|", value)]


def _clean_cell(value: str) -> str:
    return re.sub(r"[*_\x60]", "", value).strip()


def _is_missing(value: str) -> bool:
    return _clean_cell(value).strip().lower() in _MISSING_VALUES


def _is_query_placeholder(value: str, request: ProductSearchRequest) -> bool:
    """Return True for missing product names or a broad search prompt echoed as a product."""
    cleaned = _clean_cell(value)
    if _is_missing(cleaned):
        return True

    if cleaned.casefold() != request.query.strip().casefold():
        return False

    # Preserve exact-product queries such as "Apple iPhone 15 128GB", but reject
    # broad shopping instructions echoed into the product/variant column.
    return bool(
        re.match(
            r"^(?:find|search|compare|recommend|suggest|show|look for|best|top)\\b",
            cleaned,
            flags=re.IGNORECASE,
        )
    )


def _find_column(headers: list[str], predicate: Callable[[str], bool]) -> int | None:
    for index, header in enumerate(headers):
        if predicate(header.lower()):
            return index
    return None


def _parse_money(value: str) -> Decimal | None:
    clean = _clean_cell(value)
    lowered = clean.lower()
    if _is_missing(clean):
        return None

    # Only an unconditional, unqualified free-shipping statement is zero.
    if re.fullmatch(r"free(?:\s+(?:shipping|delivery))?", lowered.strip()):
        return Decimal("0")
    if re.search(r"\bfree\b", lowered):
        # For example, "Free shipping above ₹2,000" is an eligibility rule,
        # not a shipping amount of ₹2,000.
        return None

    # Ranges, starting prices and instalment amounts are not a single listed price.
    if re.search(
        r"\b(?:from|starting|onwards|per\s+month|monthly|emi|instalment|installment)\b|/\s*(?:month|mo|week|day)\b",
        lowered,
    ):
        return None

    numeric_tokens = re.findall(r"(?<![A-Za-z])[0-9][0-9,]*(?:\.\d{1,2})?", clean)
    if len(numeric_tokens) != 1:
        return None

    has_currency = bool(re.search(r"₹|\bINR\b|\bRs\.?\b", clean, re.IGNORECASE))
    is_plain_number = bool(
        re.fullmatch(r"\s*[0-9][0-9,]*(?:\.\d{1,2})?\s*", clean)
    )
    if not (has_currency or is_plain_number):
        return None

    try:
        return Decimal(numeric_tokens[0].replace(",", ""))
    except InvalidOperation:
        return None

def _parse_rating(value: str) -> Decimal | None:
    if _is_missing(value):
        return None
    match = re.search(r"(?<!\d)([0-5](?:\.\d+)?)\s*(?:/\s*5|out of 5)?", value)
    if not match:
        return None
    try:
        rating = Decimal(match.group(1))
    except InvalidOperation:
        return None
    return rating if Decimal("0") <= rating <= Decimal("5") else None


def _parse_review_count(value: str) -> int | None:
    if _is_missing(value):
        return None
    match = re.search(r"(?<!\d)([0-9][0-9,]*)\s*(?:reviews?|ratings?)\b", value, re.I)
    if not match:
        match = re.fullmatch(r"\s*([0-9][0-9,]*)\s*", value)
    if not match:
        return None
    try:
        return int(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _extract_url(value: str) -> str | None:
    markdown_link = re.search(r"\[[^\]]*\]\((https?://[^)\s]+)\)", value, re.I)
    if markdown_link:
        return markdown_link.group(1).rstrip(".,")
    raw_url = re.search(r"https?://[^\s)\]>]+", value, re.I)
    return raw_url.group(0).rstrip(".,") if raw_url else None


def _extract_table_deals(
    answer: str,
    request: ProductSearchRequest,
    checked_at: datetime,
) -> list[ShoppingDeal]:
    lines = answer.splitlines()
    extracted: list[ShoppingDeal] = []
    seen: set[tuple[str, str | None, str | None]] = set()

    for line_index in range(len(lines) - 1):
        if "|" not in lines[line_index] or "|" not in lines[line_index + 1]:
            continue

        headers = [_clean_cell(cell).lower() for cell in _split_markdown_row(lines[line_index])]
        separator = _split_markdown_row(lines[line_index + 1])
        if not separator or not all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in separator):
            continue

        retailer_column = _find_column(headers, lambda value: "retailer" in value)
        if retailer_column is None:
            continue

        product_column = _find_column(
            headers,
            lambda value: "product" in value or "variant" in value,
        )
        listed_price_column = _find_column(
            headers,
            lambda value: "listed" in value and "price" in value,
        )
        shipping_column = _find_column(headers, lambda value: "shipping" in value)
        fees_column = _find_column(
            headers,
            lambda value: "fee" in value or "mandatory charge" in value,
        )
        discount_column = _find_column(
            headers,
            lambda value: "discount" in value and "unconditional" in value,
        )
        conditional_offers_column = _find_column(
            headers,
            lambda value: "conditional offer" in value or value == "offers" or "offer details" in value,
        )
        seller_column = _find_column(headers, lambda value: "seller" in value)
        rating_column = _find_column(headers, lambda value: "rating" in value)
        reviews_column = _find_column(headers, lambda value: "review" in value)
        delivery_column = _find_column(
            headers,
            lambda value: "delivery" in value or "availability" in value,
        )
        source_column = _find_column(
            headers,
            lambda value: "source" in value or "product link" in value or value in {"link", "url"},
        )

        for row_line in lines[line_index + 2 :]:
            if not row_line.strip() or "|" not in row_line:
                break
            cells = _split_markdown_row(row_line)
            if len(cells) != len(headers):
                break

            retailer_name = _clean_cell(cells[retailer_column])
            if _is_missing(retailer_name):
                continue

            def cell_at(column: int | None) -> str:
                return _clean_cell(cells[column]) if column is not None else ""

            product_name = cell_at(product_column)
            if _is_query_placeholder(product_name, request):
                # A request is not a product identity. Skip placeholder rows instead
                # of creating misleading retailer candidates from the user's query.
                continue

            listed_price = _parse_money(cell_at(listed_price_column))
            shipping_cost = _parse_money(cell_at(shipping_column))
            mandatory_fees = _parse_money(cell_at(fees_column))
            rating_text = cell_at(rating_column)
            reviews_text = cell_at(reviews_column) or rating_text
            rating = _parse_rating(rating_text)
            review_count = _parse_review_count(reviews_text)
            delivery_text = cell_at(delivery_column)
            product_url = _extract_url(cells[source_column]) if source_column is not None else None

            evidence_fields = ["product_url"] if product_url else []
            for field_name, field_value in (
                ("listed_price", listed_price),
                ("shipping_cost", shipping_cost),
                ("mandatory_fees", mandatory_fees),
                ("rating", rating),
                ("review_count", review_count),
            ):
                if field_value is not None:
                    evidence_fields.append(field_name)

            source_evidence = []
            if product_url:
                try:
                    evidence = SourceEvidence(
                        source_name=retailer_name,
                        source_type=SourceType.OTHER,
                        url=product_url,
                        checked_at=checked_at,
                        field_supported=evidence_fields or ["product_url"],
                        evidence_summary=(
                            "This URL was included in the agent report. Its page content "
                            "has not yet been independently mapped to the extracted fields."
                        ),
                        verification_status=VerificationStatus.NOT_VERIFIED,
                    )
                except ValidationError:
                    # A malformed link must not abort the whole search result.
                    product_url = None
                else:
                    source_evidence.append(evidence)

            discount_text = cell_at(discount_column)
            unverified_discount_notes = (
                discount_text if not _is_missing(discount_text) else None
            )

            reported_offers: list[Offer] = []
            conditional_text = cell_at(conditional_offers_column)
            if not _is_missing(conditional_text):
                reported_offers.append(
                    Offer(
                        offer_type=OfferType.OTHER,
                        description=f"Reported offer (not independently verified): {conditional_text}",
                        is_conditional=True,
                        verification_status=VerificationStatus.NOT_VERIFIED,
                    )
                )

            identity = ProductIdentity(
                canonical_name=product_name,
                condition=request.condition,
            )
            seller_name = (
                cell_at(seller_column)
                if seller_column is not None and not _is_missing(cell_at(seller_column))
                else None
            )
            dedupe_key = (
                retailer_name.lower(),
                product_url,
                seller_name.lower() if seller_name else None,
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            extracted.append(
                ShoppingDeal(
                    product_identity=identity,
                    retailer_name=retailer_name,
                    seller_name=seller_name,
                    product_url=product_url,
                    listed_price=listed_price,
                    currency=request.currency,
                    shipping_cost=shipping_cost,
                    mandatory_fees=mandatory_fees,
                    unverified_discount_notes=unverified_discount_notes,
                    rating=rating,
                    review_count=review_count,
                    # Reported stock text is retained separately; availability stays unknown
                    # until a verified retailer page supports the specific status.
                    availability_notes=(
                        delivery_text if delivery_text and not _is_missing(delivery_text) else None
                    ),
                    offers=reported_offers,
                    source_evidence=source_evidence,
                    checked_at=checked_at,
                )
            )
            if len(extracted) >= 20:
                return extracted

    return extracted


def extract_structured_deals(
    answer: str,
    request: ProductSearchRequest,
    checked_at: datetime | None = None,
) -> list[ShoppingDeal]:
    """Parse retailer rows, but never promote agent-reported fields to verified data."""
    timestamp = checked_at or datetime.now(timezone.utc)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("checked_at must include a timezone.")
    return _extract_table_deals(answer, request, timestamp)
