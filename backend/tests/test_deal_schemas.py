"""Tests for typed shopping-deal schemas and safe price calculations."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from backend.app.schemas.deals import (
    AvailabilityStatus,
    Offer,
    OfferType,
    ProductIdentity,
    ShoppingDeal,
    SourceEvidence,
    SourceType,
    VerificationStatus,
)


def _base_deal(**overrides):
    payload = {
        "product_identity": {
            "canonical_name": "Example Phone 128GB",
            "brand": "Example",
            "model_number": "EX-128",
            "variant_attributes": {"storage": "128GB", "colour": "black"},
            "condition": "new",
            "match_confidence": "0.98",
        },
        "retailer_name": "Example Retailer",
        "product_url": "https://retailer.example/product",
        "listed_price": "50000.00",
        "currency": "inr",
        "shipping_cost": "0.00",
        "mandatory_fees": "100.00",
        "verified_unconditional_discount": "2000.00",
        "rating": "4.5",
        "review_count": 1200,
        "availability_status": AvailabilityStatus.IN_STOCK,
        "source_evidence": [
            {
                "source_name": "Example Retailer",
                "source_type": "retailer_product_page",
                "url": "https://retailer.example/product",
                "checked_at": datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
                "field_supported": [
                    "listed_price",
                    "shipping_cost",
                    "mandatory_fees",
                    "verified_unconditional_discount",
                    "rating",
                    "review_count",
                ],
                "evidence_summary": "Retailer product page displays the listed price, fees, discount, rating and review count.",
                "verification_status": "verified",
            }
        ],
        "checked_at": datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
    }
    payload.update(overrides)
    return payload


def test_deal_calculates_payable_price_from_known_components() -> None:
    deal = ShoppingDeal.model_validate(_base_deal())

    assert deal.currency == "INR"
    assert deal.standard_payable_price == Decimal("48100.00")


@pytest.mark.parametrize(
    "missing_component",
    ["listed_price", "shipping_cost", "mandatory_fees", "verified_unconditional_discount"],
)
def test_unknown_price_component_keeps_payable_price_unknown(missing_component: str) -> None:
    payload = _base_deal()
    payload[missing_component] = None

    deal = ShoppingDeal.model_validate(payload)

    assert deal.standard_payable_price is None


def test_cannot_supply_payable_price_when_a_component_is_unknown() -> None:
    payload = _base_deal(shipping_cost=None, standard_payable_price="48100.00")

    with pytest.raises(ValidationError, match="requires all price components"):
        ShoppingDeal.model_validate(payload)


def test_unverified_price_fields_do_not_produce_a_payable_price_or_value_score() -> None:
    payload = _base_deal()
    payload["source_evidence"][0]["verification_status"] = "partially_verified"

    deal = ShoppingDeal.model_validate(payload)

    assert deal.standard_payable_price is None
    assert deal.value_score is None


def test_missing_field_level_price_evidence_keeps_payable_price_unknown() -> None:
    payload = _base_deal()
    payload["source_evidence"][0]["field_supported"].remove("shipping_cost")

    deal = ShoppingDeal.model_validate(payload)

    assert deal.standard_payable_price is None


def test_search_result_snippet_cannot_support_verified_price_or_value_score() -> None:
    payload = _base_deal()
    payload["source_evidence"][0]["source_type"] = "search_result"

    deal = ShoppingDeal.model_validate(payload)

    assert deal.standard_payable_price is None
    assert deal.value_score is None


def test_rejects_non_deterministic_or_inconsistent_payable_price() -> None:
    with pytest.raises(ValidationError, match="does not match"):
        ShoppingDeal.model_validate(_base_deal(standard_payable_price="47000.00"))


def test_rejects_discount_larger_than_pre_discount_total() -> None:
    with pytest.raises(ValidationError, match="cannot exceed"):
        ShoppingDeal.model_validate(
            _base_deal(verified_unconditional_discount="60000.00")
        )


def test_value_score_uses_normalized_rating_and_review_count() -> None:
    deal = ShoppingDeal.model_validate(_base_deal())

    assert deal.value_score is not None
    assert deal.value_score == (
        (Decimal("4.5") / Decimal("5")) * Decimal(1201).ln() / Decimal(10).ln()
    ).quantize(Decimal("0.000001"))


@pytest.mark.parametrize("missing_field", ["rating", "review_count"])
def test_value_score_remains_unknown_when_inputs_are_missing(missing_field: str) -> None:
    deal = ShoppingDeal.model_validate(_base_deal(**{missing_field: None}))

    assert deal.value_score is None


def test_cannot_supply_value_score_when_inputs_are_missing() -> None:
    with pytest.raises(ValidationError, match="requires verified rating and review_count evidence"):
        ShoppingDeal.model_validate(
            _base_deal(rating=None, value_score="1.2")
        )


def test_conditional_offer_is_kept_separate_from_standard_price() -> None:
    deal = ShoppingDeal.model_validate(
        _base_deal(
            offers=[
                {
                    "offer_type": OfferType.BANK_INSTANT_DISCOUNT,
                    "description": "Eligible bank card discount",
                    "discount_amount": "5000",
                    "is_conditional": True,
                    "verification_status": VerificationStatus.VERIFIED,
                    "source_evidence": [
                        {
                            "source_name": "Bank offer terms",
                            "source_type": "offer_terms",
                            "url": "https://retailer.example/offers",
                            "checked_at": datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
                            "field_supported": ["discount_amount", "eligibility_conditions"],
                            "evidence_summary": "Published terms specify the eligible bank discount.",
                            "verification_status": "verified",
                        }
                    ],
                }
            ]
        )
    )

    assert deal.standard_payable_price == Decimal("48100.00")
    assert deal.offers[0].discount_amount == Decimal("5000")
    assert deal.offers[0].is_conditional is True


def test_unconditional_offer_must_be_verified_and_have_amount() -> None:
    with pytest.raises(ValidationError, match="must be verified"):
        Offer(
            offer_type=OfferType.SALE,
            description="Unconditional sale discount",
            discount_amount="1000",
            is_conditional=False,
        )


def test_verified_offer_requires_source_evidence() -> None:
    with pytest.raises(ValidationError, match="requires source evidence"):
        Offer(
            offer_type=OfferType.SALE,
            description="Verified sale discount",
            discount_amount="1000",
            is_conditional=True,
            verification_status=VerificationStatus.VERIFIED,
        )


def test_source_evidence_requires_http_url_and_timezone_aware_timestamp() -> None:
    evidence = SourceEvidence(
        source_name="Example Retailer",
        source_type=SourceType.RETAILER_PRODUCT_PAGE,
        url="https://retailer.example/product",
        checked_at=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
        field_supported=["listed_price", "product_url"],
        evidence_summary="Product page shows the listed price and model.",
        verification_status=VerificationStatus.VERIFIED,
    )

    assert evidence.verification_status == VerificationStatus.VERIFIED

    with pytest.raises(ValidationError):
        SourceEvidence(
            source_name="Example Retailer",
            source_type=SourceType.RETAILER_PRODUCT_PAGE,
            url="ftp://retailer.example/product",
            checked_at=datetime(2026, 12, 2, 10, 0),
            field_supported=["listed_price"],
            evidence_summary="No verified evidence.",
        )


def test_product_identity_rejects_confidence_outside_zero_to_one() -> None:
    with pytest.raises(ValidationError):
        ProductIdentity(canonical_name="Example Phone", match_confidence="1.1")
