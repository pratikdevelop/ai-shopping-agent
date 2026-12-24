"""Tests for conservative deterministic product-page field extraction."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from backend.app.schemas.deals import (
    AvailabilityStatus,
    ProductIdentity,
    ShoppingDeal,
    SourceType,
    VerificationStatus,
)
from backend.app.schemas.shopping import ProductSearchRequest
from backend.app.services.page_field_extractor import (
    apply_verified_page_fields,
    extract_product_page_fields,
)

INDIA_TIMEZONE = ZoneInfo("Asia/Kolkata")
CHECKED_AT = datetime(2026, 12, 24, 10, 0, tzinfo=INDIA_TIMEZONE)


def test_extracts_only_explicitly_labelled_product_fields() -> None:
    content = """
Product title: Acer Aspire 5 A515-58M
Model number: A515-58M-55X2
RAM: 16 GB DDR5
Storage: 512 GB SSD
Processor: Intel Core i5-1335U
Price: ₹57,990
Shipping charges: Free
Sold by: Acer Store
Customer rating: 4.3 out of 5
Review count: 1,234 reviews
Availability: In stock
"""

    values, excerpts = extract_product_page_fields(content)

    assert values == {
        "product_name": "Acer Aspire 5 A515-58M",
        "model_number": "A515-58M-55X2",
        "ram": "16GB",
        "storage": "512GB",
        "processor": "Intel Core i5-1335U",
        "listed_price": Decimal("57990"),
        "shipping_cost": Decimal("0"),
        "seller_name": "Acer Store",
        "rating": Decimal("4.3"),
        "review_count": 1234,
        "availability": AvailabilityStatus.IN_STOCK,
    }
    assert excerpts["listed_price"] == "Price: ₹57,990"
    assert excerpts["ram"] == "RAM: 16 GB DDR5"


def test_parses_rupee_amount_with_optional_space_after_symbol() -> None:
    values, _ = extract_product_page_fields("Price: ₹ 57,990")

    assert values["listed_price"] == Decimal("57990")


def test_rejects_conditional_free_shipping_and_ambiguous_prices() -> None:
    content = """
Shipping: Free delivery for Prime members
Price: ₹57,990 (save ₹5,000)
Rating: 4.3 out of 5 stars
Review count: 1,234 ratings
"""

    values, _ = extract_product_page_fields(content)

    assert "shipping_cost" not in values
    assert "listed_price" not in values
    assert values["rating"] == Decimal("4.3")
    assert values["review_count"] == 1234


def test_capacity_normalization_handles_tb_and_gb() -> None:
    content = """
RAM: 16 GB DDR5
Storage: 1 TB SSD
"""

    values, _ = extract_product_page_fields(content)

    assert values["ram"] == "16GB"
    assert values["storage"] == "1024GB"


def test_applies_verified_page_fields_only_to_matching_product_url() -> None:
    request = ProductSearchRequest(
        query="Laptop with 16GB RAM and 512GB SSD"
    )
    deal = ShoppingDeal(
        product_identity=ProductIdentity(canonical_name="Candidate laptop from search report"),
        retailer_name="Retailer A",
        product_url="https://retailer.example/laptop-123",
        listed_price="60000",
        checked_at=CHECKED_AT,
    )
    page_reads = [
        {
            "url": "https://RETAILER.example/laptop-123#specifications",
            "content": """
Product title: Acer Aspire 5 A515-58M
Model number: A515-58M-55X2
RAM: 16GB DDR5
Storage: 512GB SSD
Processor: Intel Core i5-1335U
Price: ₹57,990
Shipping: Free
Sold by: Acer Store
Customer rating: 4.3/5
Review count: 1,234
Availability: In stock
""",
        },
        {
            "url": "https://retailer.example/other-product",
            "content": "Price: ₹1,000",
        },
    ]

    updated, warnings, field_count = apply_verified_page_fields(
        [deal],
        page_reads,
        request,
        CHECKED_AT,
    )

    result = updated[0]
    assert field_count == 11
    assert result.product_identity.canonical_name == "Acer Aspire 5 A515-58M"
    assert result.product_identity.model_number == "A515-58M-55X2"
    assert result.product_identity.variant_attributes["ram"] == "16GB"
    assert result.product_identity.variant_attributes["storage"] == "512GB"
    assert result.listed_price == Decimal("57990")
    assert result.shipping_cost == Decimal("0")
    assert result.seller_name == "Acer Store"
    assert result.rating == Decimal("4.3")
    assert result.review_count == 1234
    assert result.availability_status == AvailabilityStatus.IN_STOCK

    verified = [
        evidence
        for evidence in result.source_evidence
        if evidence.verification_status == VerificationStatus.VERIFIED
    ]
    assert len(verified) == 1
    assert verified[0].source_type == SourceType.RETAILER_PRODUCT_PAGE
    assert "listed_price" in verified[0].field_supported
    assert "ram" in verified[0].field_supported
    assert "storage" in verified[0].field_supported
    assert result.standard_payable_price is None
    expected_value_score = (
        (Decimal("4.3") / Decimal("5"))
        * Decimal(1235).ln()
        / Decimal(10).ln()
    ).quantize(Decimal("0.000001"))
    assert result.value_score == expected_value_score
    assert warnings == []


def test_required_variant_conflict_prevents_all_field_promotion() -> None:
    request = ProductSearchRequest(
        query="Laptop with 16GB RAM and 512GB SSD"
    )
    deal = ShoppingDeal(
        product_identity=ProductIdentity(canonical_name="Candidate laptop"),
        retailer_name="Retailer A",
        product_url="https://retailer.example/laptop-123",
        listed_price="60000",
        checked_at=CHECKED_AT,
    )
    page_reads = [
        {
            "url": "https://retailer.example/laptop-123",
            "content": """
Product title: Example Laptop
RAM: 8GB
Storage: 512GB SSD
Price: ₹49,990
""",
        }
    ]

    updated, warnings, field_count = apply_verified_page_fields(
        [deal],
        page_reads,
        request,
        CHECKED_AT,
    )

    result = updated[0]
    assert field_count == 0
    assert result.listed_price == Decimal("60000")
    assert result.source_evidence == []
    assert "does not match required 16GB" in result.product_identity.match_notes
    assert any("not promoted" in warning for warning in warnings)


def test_missing_required_variant_is_reported_as_unknown_not_assumed() -> None:
    request = ProductSearchRequest(
        query="Laptop with 16GB RAM and 512GB SSD"
    )
    deal = ShoppingDeal(
        product_identity=ProductIdentity(canonical_name="Candidate laptop"),
        retailer_name="Retailer A",
        product_url="https://retailer.example/laptop-123",
        checked_at=CHECKED_AT,
    )
    page_reads = [
        {
            "url": "https://retailer.example/laptop-123",
            "content": """
Product title: Example Laptop
Storage: 512GB SSD
Price: ₹49,990
""",
        }
    ]

    updated, warnings, field_count = apply_verified_page_fields(
        [deal],
        page_reads,
        request,
        CHECKED_AT,
    )

    result = updated[0]
    verified = next(
        evidence
        for evidence in result.source_evidence
        if evidence.verification_status == VerificationStatus.VERIFIED
    )
    assert "ram" not in verified.field_supported
    assert "storage" in verified.field_supported
    assert result.product_identity.match_confidence is None
    assert "RAM" in result.product_identity.match_notes
    assert any("ram" in warning for warning in warnings)
    assert field_count == 3


def test_unmatched_page_url_cannot_update_a_deal() -> None:
    request = ProductSearchRequest(query="Laptop with 16GB RAM and 512GB SSD")
    deal = ShoppingDeal(
        product_identity=ProductIdentity(canonical_name="Candidate laptop"),
        retailer_name="Retailer A",
        product_url="https://retailer.example/laptop-123",
        checked_at=CHECKED_AT,
    )

    updated, warnings, field_count = apply_verified_page_fields(
        [deal],
        [{"url": "https://retailer.example/other", "content": "Price: ₹100"}],
        request,
        CHECKED_AT,
    )

    assert updated[0].listed_price is None
    assert updated[0].source_evidence == []
    assert field_count == 0
    assert warnings == []
