"""Conservative, deterministic extraction of labelled product-page fields.

Only explicit, unambiguous labels are parsed. Search snippets and free-form
sentences are not treated as verified field evidence.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from backend.app.schemas.deals import (
    AvailabilityStatus,
    Offer,
    OfferType,
    ShoppingDeal,
    SourceEvidence,
    SourceType,
    VerificationStatus,
)
from backend.app.schemas.shopping import ProductSearchRequest


_LABELS: dict[str, tuple[str, ...]] = {
    "product_name": (
        "product title",
        "product name",
        "item title",
        "page title",
    ),
    "model_number": (
        "model number",
        "model no",
        "model no.",
        "model",
        "part number",
        "manufacturer part number",
    ),
    "ram": (
        "installed ram",
        "ram",
        "memory",
    ),
    "storage": (
        "storage capacity",
        "internal storage",
        "ssd capacity",
        "storage",
    ),
    "processor": (
        "processor",
        "cpu",
    ),
    "listed_price": (
        "selling price",
        "current price",
        "deal price",
        "price including taxes",
        "price incl. taxes",
        "price",
    ),
    "shipping_cost": (
        "shipping charges",
        "shipping fee",
        "delivery charges",
        "delivery fee",
        "shipping",
    ),
    "mandatory_fees": (
        "mandatory fees",
        "mandatory charges",
        "required fees",
        "required charges",
    ),
    "verified_unconditional_discount": (
        "unconditional discount",
        "unconditional sale discount",
        "guaranteed unconditional discount",
    ),
    "seller_name": (
        "sold by",
        "seller name",
        "seller",
    ),
    "rating": (
        "customer rating",
        "product rating",
        "rating",
    ),
    "review_count": (
        "review count",
        "customer reviews",
        "total ratings",
        "ratings count",
        "reviews",
        "ratings",
    ),
    "availability": (
        "availability",
        "stock status",
    ),
}


def _clean_line(line: str) -> str:
    return re.sub(r"[*_`]", "", line).strip()


def _labelled_value_for_labels(
    content: str, labels: tuple[str, ...]
) -> tuple[str, str] | None:
    label_pattern = "|".join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    pattern = re.compile(
        rf"^\s*(?:[-•]\s*)?(?:{label_pattern})\s*[:：]\s*(.*?)\s*$",
        re.IGNORECASE,
    )
    for raw_line in content.splitlines():
        line = _clean_line(raw_line)
        match = pattern.match(line)
        if match and match.group(1):
            value = match.group(1).strip().strip("|")
            if value:
                return value, line[:500]
    return None


def _labelled_value(content: str, field_name: str) -> tuple[str, str] | None:
    return _labelled_value_for_labels(content, _LABELS[field_name])


_OFFER_LABELS: tuple[tuple[OfferType, tuple[str, ...]], ...] = (
    (OfferType.BANK_INSTANT_DISCOUNT, ("bank offer", "bank discount", "bank instant discount")),
    (OfferType.COUPON, ("coupon offer", "coupon")),
    (OfferType.CASHBACK, ("cashback offer", "cashback")),
    (OfferType.EXCHANGE, ("exchange offer", "exchange")),
    (OfferType.EMI, ("emi offer", "emi")),
    (OfferType.WALLET, ("wallet offer", "wallet discount")),
    (OfferType.SALE, ("sale offer",)),
)


def _extract_conditional_offers(content: str) -> list[tuple[OfferType, str, str]]:
    offers: list[tuple[OfferType, str, str]] = []
    for raw_line in content.splitlines():
        line = _clean_line(raw_line)
        for offer_type, labels in _OFFER_LABELS:
            found = _labelled_value_for_labels(line, labels)
            if found:
                description, excerpt = found
                if 2 <= len(description) <= 1000:
                    offers.append((offer_type, description, excerpt))
                break
    return offers

def _parse_capacity(value: str) -> str | None:
    match = re.search(r"(?<!\d)(\d+(?:\.\d+)?)\s*(GB|TB)\b", value, re.IGNORECASE)
    if not match:
        return None
    amount = Decimal(match.group(1))
    unit = match.group(2).upper()
    if unit == "TB":
        amount *= Decimal("1024")
    if amount == amount.to_integral_value():
        return f"{int(amount)}GB"
    return f"{amount.normalize()}GB"


def _capacity_gb(value: str | None) -> Decimal | None:
    normalized = _parse_capacity(value or "")
    if not normalized:
        return None
    try:
        return Decimal(normalized[:-2])
    except InvalidOperation:
        return None


def _parse_money(value: str) -> Decimal | None:
    cleaned = value.strip()
    match = re.fullmatch(
        r"(?:₹\s*|INR\s*|Rs\.?\s*)([0-9][0-9,]*(?:\.\d{1,2})?)",
        cleaned,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    try:
        return Decimal(match.group(1).replace(",", ""))
    except InvalidOperation:
        return None


def _parse_shipping(value: str) -> Decimal | None:
    cleaned = value.strip()
    if re.fullmatch(r"(?:free|free delivery|free shipping)", cleaned, re.IGNORECASE):
        return Decimal("0")
    if re.search(r"\b(?:above|over|prime|member|membership|selected|eligible|with card)\b", cleaned, re.I):
        return None
    return _parse_money(cleaned)


def _parse_rating(value: str) -> Decimal | None:
    match = re.fullmatch(
        r"\s*([0-5](?:\.\d+)?)\s*(?:/\s*5|out of 5(?: stars?)?)?\s*",
        value,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    try:
        rating = Decimal(match.group(1))
    except InvalidOperation:
        return None
    return rating if Decimal("0") <= rating <= Decimal("5") else None


def _parse_count(value: str) -> int | None:
    match = re.fullmatch(
        r"\s*([0-9][0-9,]*)\s*(?:reviews?|ratings?)?\s*",
        value,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    try:
        return int(match.group(1).replace(",", ""))
    except ValueError:
        return None


def _parse_availability(value: str) -> AvailabilityStatus:
    normalized = value.strip().lower()
    if re.fullmatch(r"(?:in stock|available|available now)", normalized):
        return AvailabilityStatus.IN_STOCK
    if re.fullmatch(r"(?:out of stock|sold out|currently unavailable|unavailable)", normalized):
        return AvailabilityStatus.OUT_OF_STOCK
    return AvailabilityStatus.UNKNOWN


def extract_product_page_fields(content: str) -> tuple[dict[str, Any], dict[str, str]]:
    """Return parsed values and their exact labelled source lines."""
    values: dict[str, Any] = {}
    excerpts: dict[str, str] = {}

    for field_name in _LABELS:
        found = _labelled_value(content, field_name)
        if not found:
            continue
        raw_value, excerpt = found
        parsed: Any = raw_value

        if field_name in {"ram", "storage"}:
            parsed = _parse_capacity(raw_value)
        elif field_name == "listed_price":
            parsed = _parse_money(raw_value)
        elif field_name == "shipping_cost":
            parsed = _parse_shipping(raw_value)
        elif field_name in {"mandatory_fees", "verified_unconditional_discount"}:
            parsed = _parse_money(raw_value)
        elif field_name == "rating":
            parsed = _parse_rating(raw_value)
        elif field_name == "review_count":
            parsed = _parse_count(raw_value)
        elif field_name == "availability":
            parsed = _parse_availability(raw_value)
            if parsed == AvailabilityStatus.UNKNOWN:
                continue
        elif field_name == "model_number":
            if len(raw_value) > 120:
                continue
            parsed = raw_value
        elif field_name == "product_name":
            if len(raw_value) < 3 or len(raw_value) > 300:
                continue
        elif field_name == "seller_name":
            if len(raw_value) < 2 or len(raw_value) > 200:
                continue
        elif field_name == "processor":
            if len(raw_value) < 2 or len(raw_value) > 120:
                continue

        if parsed is not None:
            values[field_name] = parsed
            excerpts[field_name] = excerpt

    return values, excerpts


def _normalize_url(value: Any) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", parts.query, ""))


def _requested_capacity(request: ProductSearchRequest, field_name: str) -> str | None:
    aliases = {
        "ram": ("ram", "memory"),
        "storage": ("storage", "ssd", "capacity"),
    }
    for key, value in request.specifications.items():
        if str(key).strip().lower() in aliases[field_name]:
            if isinstance(value, (int, float, Decimal)):
                suffix = "GB"
                return _parse_capacity(f"{value}{suffix}")
            if isinstance(value, str):
                return _parse_capacity(value)

    query = request.query
    if field_name == "ram":
        match = re.search(r"\b(\d+(?:\.\d+)?)\s*(GB|TB)\s*RAM\b", query, re.I)
    else:
        match = re.search(
            r"\b(\d+(?:\.\d+)?)\s*(GB|TB)\s*(?:SSD|storage|HDD)\b",
            query,
            re.I,
        )
    return _parse_capacity(match.group(0)) if match else None


def _capacity_matches(expected: str, actual: str) -> bool:
    expected_gb = _capacity_gb(expected)
    actual_gb = _capacity_gb(actual)
    return expected_gb is not None and expected_gb == actual_gb


def apply_verified_page_fields(
    deals: list[ShoppingDeal],
    page_reads: list[dict[str, str]],
    request: ProductSearchRequest,
    checked_at,
) -> tuple[list[ShoppingDeal], list[str], int]:
    """Apply only explicit labelled fields from the exact matched product URL.

    Hard conflicts against required RAM/storage reject all field promotion for
    that candidate. Missing requested specs remain unknown and are surfaced.
    """
    pages = {
        _normalize_url(item.get("url")): item.get("content", "")
        for item in page_reads
        if _normalize_url(item.get("url")) and item.get("content", "").strip()
    }
    warnings: list[str] = []
    updated_deals: list[ShoppingDeal] = []
    verified_field_count = 0

    for deal in deals:
        normalized_url = _normalize_url(deal.product_url)
        content = pages.get(normalized_url)
        if not content:
            updated_deals.append(deal)
            continue

        values, excerpts = extract_product_page_fields(content)
        conditional_offers = _extract_conditional_offers(content)
        if not values and not conditional_offers:
            warnings.append(
                f"Page content for {deal.retailer_name} was read, but no supported labelled product fields were extracted."
            )
            updated_deals.append(deal)
            continue

        identity = deal.product_identity
        conflicts: list[str] = []
        missing_specs: list[str] = []
        for field_name in ("ram", "storage"):
            expected = _requested_capacity(request, field_name)
            actual = values.get(field_name)
            if expected and actual and not _capacity_matches(expected, actual):
                conflicts.append(f"{field_name.upper()} {actual} does not match required {expected}")
            elif expected and not actual:
                missing_specs.append(field_name.upper())

        requested_model = request.specifications.get("model_number")
        actual_model = values.get("model_number")
        if requested_model and actual_model and str(requested_model).strip().casefold() != str(actual_model).strip().casefold():
            conflicts.append(f"model number {actual_model} does not match required {requested_model}")

        payload = deal.model_dump(mode="python")
        identity_payload = identity.model_dump(mode="python")

        if conflicts:
            identity_payload["match_confidence"] = None
            identity_payload["match_notes"] = "Product page conflicts with required specifications: " + "; ".join(conflicts)
            payload["product_identity"] = identity_payload
            updated_deals.append(ShoppingDeal.model_validate(payload))
            warnings.append(
                f"{deal.retailer_name} listing was not promoted: " + "; ".join(conflicts) + "."
            )
            continue

        field_supported: list[str] = []
        for source_field, target_field in (
            ("product_name", "product_name"),
            ("model_number", "model_number"),
            ("ram", "ram"),
            ("storage", "storage"),
            ("processor", "processor"),
            ("listed_price", "listed_price"),
            ("shipping_cost", "shipping_cost"),
            ("mandatory_fees", "mandatory_fees"),
            ("verified_unconditional_discount", "verified_unconditional_discount"),
            ("seller_name", "seller_name"),
            ("rating", "rating"),
            ("review_count", "review_count"),
            ("availability", "availability_status"),
        ):
            if source_field not in values:
                continue
            field_supported.append(target_field)
            value = values[source_field]
            if source_field == "product_name":
                identity_payload["canonical_name"] = value
            elif source_field == "model_number":
                identity_payload["model_number"] = value
            elif source_field in {"ram", "storage", "processor"}:
                attributes = dict(identity_payload.get("variant_attributes") or {})
                attributes[source_field] = value
                identity_payload["variant_attributes"] = attributes
            elif source_field == "availability":
                payload[target_field] = value
            else:
                payload[target_field] = value

        if missing_specs:
            note = "Requested specs not exposed in labelled page fields: " + ", ".join(missing_specs)
            previous = identity_payload.get("match_notes")
            identity_payload["match_notes"] = f"{previous}; {note}" if previous else note
            warnings.append(f"{deal.retailer_name}: {note.lower()}.")

        payload["product_identity"] = identity_payload
        if conditional_offers:
            existing = list(payload.get("offers") or [])
            offer_evidence = SourceEvidence(
                source_name=deal.retailer_name,
                source_type=SourceType.RETAILER_PRODUCT_PAGE,
                url=normalized_url,
                checked_at=checked_at,
                field_supported=["offer_description"],
                evidence_summary=(
                    "Offer description explicitly labelled on the successfully read retailer product page. "
                    + " | ".join(excerpt for _, _, excerpt in conditional_offers)
                )[:2000],
                verification_status=VerificationStatus.VERIFIED,
            )
            for offer_type, description, _ in conditional_offers:
                existing.append(
                    Offer(
                        offer_type=offer_type,
                        description=description,
                        is_conditional=True,
                        verification_status=VerificationStatus.VERIFIED,
                        source_evidence=[offer_evidence],
                    ).model_dump(mode="python")
                )
            payload["offers"] = existing

        if field_supported:
            summary_parts = [
                f"{name}: {excerpts[name]}"
                for name in excerpts
                if name in values
            ]
            evidence = SourceEvidence(
                source_name=deal.retailer_name,
                source_type=SourceType.RETAILER_PRODUCT_PAGE,
                url=normalized_url,
                checked_at=checked_at,
                field_supported=field_supported,
                evidence_summary=(
                    "Deterministic labelled-field extraction from the successfully read "
                    "retailer product page. " + " | ".join(summary_parts)
                )[:2000],
                verification_status=VerificationStatus.VERIFIED,
            )
            payload["source_evidence"] = [
                item.model_dump(mode="python") if isinstance(item, SourceEvidence) else item
                for item in deal.source_evidence
            ] + [evidence.model_dump(mode="python")]
            verified_field_count += len(field_supported)

        updated_deals.append(ShoppingDeal.model_validate(payload))

    return updated_deals, list(dict.fromkeys(warnings)), verified_field_count
