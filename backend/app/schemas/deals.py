"""Typed, evidence-aware shopping deal and offer schemas."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    PARTIALLY_VERIFIED = "partially_verified"
    NOT_VERIFIED = "not_verified"
    UNAVAILABLE = "unavailable"


class SourceType(StrEnum):
    RETAILER_PRODUCT_PAGE = "retailer_product_page"
    OFFICIAL_BRAND_PAGE = "official_brand_page"
    OFFER_TERMS = "offer_terms"
    SEARCH_RESULT = "search_result"
    LOCAL_BUSINESS_LISTING = "local_business_listing"
    OTHER = "other"


class AvailabilityStatus(StrEnum):
    IN_STOCK = "in_stock"
    OUT_OF_STOCK = "out_of_stock"
    UNKNOWN = "unknown"


class LocalStoreStatus(StrEnum):
    STORE_LISTED = "store_listed"
    STOCK_INDICATED_ONLINE = "stock_indicated_online"
    STOCK_CONFIRMED_BY_STORE = "stock_confirmed_by_store"
    NOT_CONFIRMED = "not_confirmed"
    NOT_FOUND = "not_found"


class OfferType(StrEnum):
    BANK_INSTANT_DISCOUNT = "bank_instant_discount"
    COUPON = "coupon"
    CASHBACK = "cashback"
    EXCHANGE = "exchange"
    EMI = "emi"
    WALLET = "wallet"
    SALE = "sale"
    OTHER = "other"


class EvidenceModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


def _require_timezone_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime values must include a timezone.")
    return value


class SourceEvidence(EvidenceModel):
    source_name: str = Field(min_length=1, max_length=200)
    source_type: SourceType
    url: AnyHttpUrl
    checked_at: datetime
    field_supported: list[str] = Field(min_length=1, max_length=30)
    evidence_summary: str = Field(min_length=1, max_length=2000)
    verification_status: VerificationStatus = VerificationStatus.NOT_VERIFIED

    @field_validator("checked_at")
    @classmethod
    def validate_checked_at(cls, value: datetime) -> datetime:
        return _require_timezone_aware(value)


class ProductIdentity(EvidenceModel):
    canonical_name: str = Field(min_length=2, max_length=300)
    brand: str | None = Field(default=None, max_length=100)
    model_number: str | None = Field(default=None, max_length=120)
    variant_attributes: dict[str, str | int | bool] = Field(default_factory=dict)
    condition: str = Field(default="new", min_length=1, max_length=40)
    match_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    match_notes: str | None = Field(default=None, max_length=1000)


class Offer(EvidenceModel):
    offer_type: OfferType
    description: str = Field(min_length=1, max_length=1000)
    discount_amount: Decimal | None = Field(default=None, ge=0)
    calculation_details: str | None = Field(default=None, max_length=1000)
    eligible_payment_method: str | None = Field(default=None, max_length=200)
    minimum_purchase: Decimal | None = Field(default=None, ge=0)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    eligibility_conditions: list[str] = Field(default_factory=list, max_length=30)
    is_conditional: bool = True
    verification_status: VerificationStatus = VerificationStatus.NOT_VERIFIED
    source_evidence: list[SourceEvidence] = Field(default_factory=list, max_length=30)

    @field_validator("valid_from", "valid_until")
    @classmethod
    def validate_offer_datetime(cls, value: datetime | None) -> datetime | None:
        return _require_timezone_aware(value) if value is not None else None

    @model_validator(mode="after")
    def validate_validity_window(self) -> "Offer":
        if self.valid_from and self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("Offer valid_until cannot be earlier than valid_from.")
        if self.verification_status == VerificationStatus.VERIFIED:
            verified_evidence = [
                evidence
                for evidence in self.source_evidence
                if evidence.verification_status == VerificationStatus.VERIFIED
                and evidence.source_type
                in {SourceType.OFFER_TERMS, SourceType.RETAILER_PRODUCT_PAGE}
            ]
            verified_fields = {
                field_name for evidence in verified_evidence for field_name in evidence.field_supported
            }
            if not verified_evidence:
                raise ValueError("A verified offer requires source evidence from verified offer terms or a retailer page.")
            if self.discount_amount is not None and "discount_amount" not in verified_fields:
                raise ValueError("A verified offer discount requires field-level source evidence.")
        if not self.is_conditional:
            if self.verification_status != VerificationStatus.VERIFIED:
                raise ValueError("An unconditional offer must be verified.")
            if self.discount_amount is None:
                raise ValueError("A verified unconditional offer requires a discount amount.")
        return self


class ShoppingDeal(EvidenceModel):
    deal_id: UUID = Field(default_factory=uuid4)
    product_identity: ProductIdentity
    retailer_name: str = Field(min_length=1, max_length=200)
    seller_name: str | None = Field(default=None, max_length=200)
    product_url: AnyHttpUrl | None = None
    listed_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    shipping_cost: Decimal | None = Field(default=None, ge=0)
    mandatory_fees: Decimal | None = Field(default=None, ge=0)
    verified_unconditional_discount: Decimal | None = Field(default=None, ge=0)
    unverified_discount_notes: str | None = Field(default=None, max_length=500)
    standard_payable_price: Decimal | None = Field(default=None, ge=0)
    rating: Decimal | None = Field(default=None, ge=0, le=5)
    review_count: int | None = Field(default=None, ge=0)
    availability_status: AvailabilityStatus = AvailabilityStatus.UNKNOWN
    local_store_status: LocalStoreStatus | None = None
    delivery_estimate: str | None = Field(default=None, max_length=300)
    availability_notes: str | None = Field(default=None, max_length=500)
    warranty_details: str | None = Field(default=None, max_length=1000)
    return_policy: str | None = Field(default=None, max_length=1000)
    offers: list[Offer] = Field(default_factory=list, max_length=50)
    source_evidence: list[SourceEvidence] = Field(default_factory=list, max_length=100)
    checked_at: datetime
    data_completeness: Decimal | None = Field(default=None, ge=0, le=1)
    value_score: Decimal | None = Field(default=None, ge=0)

    @field_validator("checked_at")
    @classmethod
    def validate_checked_at(cls, value: datetime) -> datetime:
        return _require_timezone_aware(value)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()

    def _has_verified_field_evidence(self, field_name: str) -> bool:
        allowed_source_types = {SourceType.RETAILER_PRODUCT_PAGE, SourceType.OFFICIAL_BRAND_PAGE}
        if field_name == "verified_unconditional_discount":
            allowed_source_types.add(SourceType.OFFER_TERMS)
        return any(
            field_name in evidence.field_supported
            and evidence.verification_status == VerificationStatus.VERIFIED
            and evidence.source_type in allowed_source_types
            for evidence in self.source_evidence
        )

    @model_validator(mode="after")
    def calculate_value_score(self) -> "ShoppingDeal":
        has_rating_evidence = (
            self._has_verified_field_evidence("rating")
            and self._has_verified_field_evidence("review_count")
        )
        if self.rating is None or self.review_count is None or not has_rating_evidence:
            if self.value_score is not None:
                raise ValueError(
                    "value_score requires verified rating and review_count evidence."
                )
            return self

        # Decimal.ln() keeps the score deterministic without binary-float math.
        log10_reviews = Decimal(self.review_count + 1).ln() / Decimal(10).ln()
        expected = ((self.rating / Decimal(5)) * log10_reviews).quantize(
            Decimal("0.000001")
        )
        if self.value_score is not None and self.value_score != expected:
            raise ValueError("value_score does not match the normalized rating formula.")
        self.value_score = expected
        return self

    @model_validator(mode="after")
    def calculate_standard_payable_price(self) -> "ShoppingDeal":
        component_fields = (
            "listed_price",
            "shipping_cost",
            "mandatory_fees",
            "verified_unconditional_discount",
        )
        components = (
            self.listed_price,
            self.shipping_cost,
            self.mandatory_fees,
            self.verified_unconditional_discount,
        )
        has_verified_components = all(
            self._has_verified_field_evidence(field_name)
            for field_name in component_fields
        )
        if any(value is None for value in components) or not has_verified_components:
            if self.standard_payable_price is not None:
                raise ValueError(
                    "standard_payable_price requires all price components and verified field-level source evidence."
                )
            return self

        listed_price, shipping_cost, mandatory_fees, discount = components
        expected = listed_price + shipping_cost + mandatory_fees - discount
        if expected < 0:
            raise ValueError("Verified unconditional discounts cannot exceed the pre-discount total.")

        if self.standard_payable_price is not None and self.standard_payable_price != expected:
            raise ValueError(
                "standard_payable_price does not match listed price + shipping + mandatory fees - verified unconditional discount."
            )

        self.standard_payable_price = expected
        return self
