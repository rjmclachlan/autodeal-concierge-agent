"""Pydantic v2 domain and tool response schemas for AutoDeal Concierge."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BuyerPreferences(BaseModel):
    """Persisted buyer configuration used across scoring and OTD calculations."""

    buyer_name: str = "Alex Rivera"
    max_otd_budget: float = Field(default=75000.0, gt=0)
    preferred_trim: str = "Premium Plus"
    require_adaptive_damping: bool = True
    require_sport_seats: bool = True
    preferred_wheel_size: int = 20
    preferred_colors: list[str] = Field(
        default_factory=lambda: [
            "Daytona Gray Pearl",
            "Mythos Black Metallic",
            "Navarra Blue Metallic",
        ]
    )
    sales_tax_rate_pct: float = Field(default=9.75, ge=0.0, le=20.0)
    finance_apr_pct: float = Field(default=3.99, ge=0.0, le=25.0)
    captive_credit_usd: float = Field(default=2500.0, ge=0.0)
    target_region: str = "Bay Area"


class VehicleSummary(BaseModel):
    """Compact vehicle representation returned by search tools."""

    vin: str
    year: int
    model: str
    trim: str
    exterior_color: str
    dealer_name: str
    dealer_city: str
    dealer_region: str
    msrp: float
    current_price: float
    dealer_website_price: float | None = None
    dealer_adds: float = 0.0
    days_on_lot: int
    has_sport_package: bool
    has_massage_seats: bool
    wheel_size: int
    availability_status: str = "ON_SITE"


class PricePoint(BaseModel):
    """Single historical price event."""

    price: float
    source: str
    recorded_at: str


class VehicleDetail(VehicleSummary):
    """Extended vehicle detail including price trajectory and add-on description."""

    interior_color: str
    body_style: str
    mileage: int
    stock_number: str
    dealer_adds_description: str | None = None
    price_discrepancy: float = 0.0
    price_history: list[PricePoint] = Field(default_factory=list)


class PriceDropEvent(BaseModel):
    """Chronological markdown event."""

    vin: str
    dealer_name: str
    year: int
    model: str
    trim: str
    exterior_color: str
    msrp: float
    prev_price: float
    new_price: float
    dollar_drop: float
    pct_drop: float
    source: str
    days_on_lot: int
    recorded_at: str


class DealScoreResult(BaseModel):
    """Deterministic 0-100 deal score with itemized breakdown."""

    vin: str
    dealer_name: str
    total_score: float
    rating_tier: Literal["Exceptional", "Strong", "Fair", "Holdout"]
    true_asking_price: float
    msrp: float
    discount_pct_off_msrp: float
    spec_match_score: float
    days_on_lot: int
    distance_miles: int | None
    breakdown: dict[str, float]


class OtdTier(BaseModel):
    """Single negotiation offer tier with itemized California-style fees."""

    tier_label: str
    strategy: str
    selling_price: float
    sales_tax: float
    doc_fee: float
    electronic_filing: float
    dmv_fees: float
    total_otd: float
    otd_with_captive_credit: float
    msrp_discount: float
    pct_discount: float
    savings_off_dealer_otd: float
    six_month_interest_cost: float
    net_captive_rebate_profit: float


class OtdMatrixResult(BaseModel):
    """Complete Out-The-Door baseline and 3-tier negotiation target matrix."""

    vin: str
    dealer_name: str
    msrp: float
    pre_credit_asking_price: float
    post_credit_asking_price: float
    captive_credit_embedded_in_listing: bool
    dealer_adds_stripped: float
    dealer_adds_description: str | None = None
    baseline_dealer_otd: float
    baseline_dealer_otd_with_credit: float
    sales_tax_rate_pct: float
    finance_apr_pct: float
    captive_credit_usd: float
    tiers: list[OtdTier]


class DealerArchetype(BaseModel):
    """Strategic pricing classification for a dealership."""

    dealer_name: str
    city: str
    region: str
    active_count: int
    avg_discount_usd: float
    avg_discount_pct: float
    max_discount_usd: float
    archetype: str
    tactical_play: str


class MarketVelocity(BaseModel):
    """Macro inventory turn and floorplan carrying-cost metrics."""

    total_active: int
    on_site: int
    in_transit: int
    avg_lot_age_days: float
    over_60d_count: int
    over_60d_pct: float
    daily_carrying_cost_per_car: float
    monthly_carrying_cost_per_car: float
    total_monthly_interest_burden: float


class MarketIntelResult(BaseModel):
    """Combined dealer archetype, market velocity, and cross-shop comps for a VIN."""

    target_vin: str
    target_dealer: str
    target_archetype: DealerArchetype
    market_velocity: MarketVelocity
    top_comps: list[dict[str, object]]
    leverage_bullets: list[str]


class QuoteComparisonResult(BaseModel):
    """Evaluation of an incoming dealer quote against deterministic OTD tiers."""

    quote_id: int
    vin: str
    dealer_name: str
    quoted_selling_price: float
    mandatory_addons: float
    doc_fee: float
    quoted_otd: float
    tier1_aggressive_otd: float
    tier2_target_otd: float
    tier3_walkaway_otd: float
    verdict: Literal["ACCEPT", "COUNTER_HARD", "WALK_AWAY"]
    recommended_counter_otd: float
    notes: str | None = None


class QuoteRecord(BaseModel):
    """Persisted dealer quote entry."""

    id: int
    quote_date: str
    quoted_selling_price: float
    doc_fee: float
    mandatory_addons_cost: float
    total_otd: float
    verdict: str | None = None
    notes: str | None = None


class NegotiationLogEntry(BaseModel):
    """Persisted negotiation timeline entry."""

    timestamp: str
    direction: str
    channel: str
    stage: str
    summary: str
    next_action: str | None = None


class NegotiationHistoryData(BaseModel):
    """Combined quote and negotiation message history for a VIN."""

    vin: str
    quotes: list[QuoteRecord] = Field(default_factory=list)
    logs: list[NegotiationLogEntry] = Field(default_factory=list)


class BaseToolResponse(BaseModel):
    """Base structured response envelope exposed to the LLM for all ADK tools."""

    status: Literal["ok", "error", "approved", "pending_confirmation"]
    error_code: str | None = None
    message: str | None = None


class SearchInventoryResponse(BaseToolResponse):
    """Typed output schema for search_inventory."""

    total_matches: int = 0
    vehicles: list[VehicleSummary] = Field(default_factory=list)


class VehicleDetailsResponse(BaseToolResponse):
    """Typed output schema for get_vehicle_details."""

    vehicle: VehicleDetail | None = None


class PriceDropsResponse(BaseToolResponse):
    """Typed output schema for get_recent_price_drops."""

    total_drops: int = 0
    price_drops: list[PriceDropEvent] = Field(default_factory=list)


class DealScoreResponse(BaseToolResponse):
    """Typed output schema for score_vehicle_deal."""

    deal_score: DealScoreResult | None = None


class OtdMatrixResponse(BaseToolResponse):
    """Typed output schema for calculate_otd_matrix."""

    otd_matrix: OtdMatrixResult | None = None


class MarketIntelResponse(BaseToolResponse):
    """Typed output schema for analyze_market_intelligence."""

    market_intel: MarketIntelResult | None = None


class BuyerPreferencesResponse(BaseToolResponse):
    """Typed output schema for save_buyer_preferences and get_buyer_preferences."""

    preferences: BuyerPreferences | None = None


class LogQuoteResponse(BaseToolResponse):
    """Typed output schema for log_dealer_quote."""

    quote_comparison: QuoteComparisonResult | None = None


class NegotiationHistoryResponse(BaseToolResponse):
    """Typed output schema for get_negotiation_history."""

    history: NegotiationHistoryData | None = None


class StrategyApprovalResponse(BaseToolResponse):
    """Typed output schema for approve_negotiation_strategy."""

    approval_summary: str = ""


class SendCounterOfferResponse(BaseToolResponse):
    """Typed output schema for the HITL-gated send_counter_offer_email tool."""

    vin: str
    dealer_name: str | None = None
    offer_otd_usd: float | None = None
    confirmation_required: bool = False
    dispatched: bool = False
    log_id: int | None = None
