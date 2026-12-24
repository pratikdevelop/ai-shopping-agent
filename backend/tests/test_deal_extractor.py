"""Tests for conservative Markdown-to-deal extraction."""

from datetime import datetime, timezone
from decimal import Decimal

from backend.app.schemas.deals import AvailabilityStatus, VerificationStatus
from backend.app.schemas.shopping import ProductSearchRequest
from backend.app.services.deal_extractor import extract_structured_deals


CHECKED_AT = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
REQUEST = ProductSearchRequest(query="Example Phone 128GB")


def test_extracts_retailer_rows_but_keeps_reported_values_unverified() -> None:
    answer = """
| Retailer | Exact product/variant | Listed price | Shipping | Mandatory fees | Unconditional discount | Conditional offers | Seller | Rating/reviews | Delivery/availability | Direct source link |
|---|---|---:|---:|---:|---|---|---|---|---|---|
| Retailer A | Example Phone 128GB | ₹50,000 | Free | ₹100 | ₹2,000 | Bank card offer | Retailer A | 4.5/5 (1,200 reviews) | In stock, delivery by 8 Dec | [Product](https://retailer-a.example/product) |
| Retailer B | Example Phone 128GB | INR 49,500 | ₹200 | Not verified | Not verified | Not verified | Marketplace seller | 4.2 (350 reviews) | Not verified | https://retailer-b.example/product
"""
    deals = extract_structured_deals(answer, REQUEST, CHECKED_AT)

    assert len(deals) == 2
    first = deals[0]
    assert first.retailer_name == "Retailer A"
    assert first.listed_price == Decimal("50000")
    assert first.shipping_cost == Decimal("0")
    assert first.mandatory_fees == Decimal("100")
    assert first.verified_unconditional_discount is None
    assert first.unverified_discount_notes == "₹2,000"
    assert first.standard_payable_price is None
    assert first.rating == Decimal("4.5")
    assert first.review_count == 1200
    assert first.value_score is None
    assert first.availability_status == AvailabilityStatus.UNKNOWN
    assert first.availability_notes == "In stock, delivery by 8 Dec"
    assert str(first.product_url) == "https://retailer-a.example/product"
    assert first.source_evidence[0].verification_status == VerificationStatus.NOT_VERIFIED
    assert first.offers[0].is_conditional is True
    assert "not independently verified" in first.offers[0].description.lower()

    second = deals[1]
    assert second.shipping_cost == Decimal("200")
    assert second.mandatory_fees is None
    assert second.review_count == 350
    assert second.standard_payable_price is None


def test_free_shipping_is_zero_but_missing_shipping_stays_unknown() -> None:
    answer = """
| Retailer | Product | Listed price | Shipping | Source link |
|---|---|---|---|---|
| Retailer A | Example Phone | ₹10,000 | Free | https://retailer-a.example/p |
| Retailer B | Example Phone | ₹9,500 | Not verified | https://retailer-b.example/p |
"""
    deals = extract_structured_deals(answer, REQUEST, CHECKED_AT)

    assert deals[0].shipping_cost == Decimal("0")
    assert deals[1].shipping_cost is None


def test_same_product_url_keeps_distinct_marketplace_sellers() -> None:
    answer = """
| Retailer | Product | Listed price | Seller | Source link |
|---|---|---|---|---|
| Marketplace | Example Phone 128GB | ₹10,000 | Seller One | https://marketplace.example/p |
| Marketplace | Example Phone 128GB | ₹10,000 | Seller Two | https://marketplace.example/p |
"""
    deals = extract_structured_deals(answer, REQUEST, CHECKED_AT)

    assert len(deals) == 2
    assert {deal.seller_name for deal in deals} == {"Seller One", "Seller Two"}


def test_conditional_free_shipping_is_not_treated_as_zero() -> None:
    answer = """
| Retailer | Product | Listed price | Shipping | Source link |
|---|---|---|---|---|
| Retailer A | Example Phone | ₹10,000 | Free shipping for Prime members | https://retailer-a.example/p |
| Retailer B | Example Phone | ₹9,500 | Free shipping above ₹2,000 | https://retailer-b.example/p |
"""
    deals = extract_structured_deals(answer, REQUEST, CHECKED_AT)

    assert deals[0].shipping_cost is None
    assert deals[1].shipping_cost is None


def test_multi_price_or_monthly_price_text_is_not_parsed_as_a_single_price() -> None:
    answer = """
| Retailer | Product | Listed price | Source link |
|---|---|---|---|
| Retailer A | Example Phone | ₹10,000 - ₹12,000 | https://retailer-a.example/p |
| Retailer B | Example Phone | From ₹999/month | https://retailer-b.example/p |
"""
    deals = extract_structured_deals(answer, REQUEST, CHECKED_AT)

    assert deals[0].listed_price is None
    assert deals[1].listed_price is None


def test_returns_empty_list_when_no_supported_comparison_table_exists() -> None:
    assert extract_structured_deals("No retailer comparison was produced.", REQUEST, CHECKED_AT) == []


def test_skips_malformed_table_rows_and_duplicate_retailer_links() -> None:
    answer = """
| Retailer | Product | Listed price | Source link |
|---|---|---|---|
| Retailer A | Example Phone | ₹10,000 | https://retailer-a.example/p |
| Retailer A | Example Phone | ₹10,000 | https://retailer-a.example/p |
| Retailer B | Example Phone | ₹9,500
"""
    deals = extract_structured_deals(answer, REQUEST, CHECKED_AT)

    assert len(deals) == 1
    assert deals[0].retailer_name == "Retailer A"


def test_rejects_naive_checked_at_timestamp() -> None:
    import pytest

    with pytest.raises(ValueError, match="must include a timezone"):
        extract_structured_deals("| Retailer | Product |\n|---|---|\n| Retailer A | Example Phone |", REQUEST, datetime(2026, 12, 2))



def test_skips_rows_that_echo_broad_search_query_as_product_identity() -> None:
    request = ProductSearchRequest(
        query="Find the best laptop under ₹60,000 in India with 16GB RAM and 512GB SSD."
    )
    answer = """
| Retailer | Exact product/variant | Listed price | Shipping | Direct source link |
|---|---|---|---|---|
| Amazon India | Find the best laptop under ₹60,000 in India with 16GB RAM and 512GB SSD. | Not verified | Not verified | Not verified |
| Flipkart | Find the best laptop under ₹60,000 in India with 16GB RAM and 512GB SSD. | Not verified | Not verified | Not verified |
"""

    assert extract_structured_deals(answer, request, CHECKED_AT) == []


def test_skips_rows_without_a_concrete_product_name() -> None:
    answer = """
| Retailer | Exact product/variant | Listed price | Shipping | Direct source link |
|---|---|---|---|---|
| Amazon India | Not verified | ₹55,000 | Free | https://amazon.example/product |
| Flipkart | — | ₹54,000 | Free | https://flipkart.example/product |
"""

    assert extract_structured_deals(answer, REQUEST, CHECKED_AT) == []
