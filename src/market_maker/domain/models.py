from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, model_validator

from market_maker.domain.enums import (
    EventType,
    OrderStatus,
    OrderType,
    RiskStatus,
    Side,
)


class BookLevel(BaseModel):
    model_config = ConfigDict(frozen=True)

    price: Decimal = Field(gt=Decimal("0"))
    size: Decimal = Field(ge=Decimal("0"))


class TradePrint(BaseModel):
    model_config = ConfigDict(frozen=True)

    price: Decimal = Field(gt=Decimal("0"))
    size: Decimal = Field(gt=Decimal("0"))
    side: Side
    timestamp_ns: int | None = Field(default=None, ge=0)


class MarketEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    event_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    event_type: EventType
    timestamp_ns: int = Field(ge=0)
    sequence: int = Field(ge=0)
    bids: list[BookLevel] = Field(default_factory=list)
    asks: list[BookLevel] = Field(default_factory=list)
    trade: TradePrint | None = None


class MarketSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str = Field(min_length=1)
    timestamp_ns: int = Field(ge=0)
    sequence: int = Field(ge=0)
    bids: list[BookLevel] = Field(default_factory=list)
    asks: list[BookLevel] = Field(default_factory=list)
    last_trade: TradePrint | None = None

    @property
    def best_bid(self) -> BookLevel | None:
        return self.bids[0] if self.bids else None

    @property
    def best_ask(self) -> BookLevel | None:
        return self.asks[0] if self.asks else None

    @property
    def mid_price(self) -> Decimal | None:
        if not self.bids or not self.asks:
            return None
        return (self.bids[0].price + self.asks[0].price) / Decimal("2")

    @property
    def spread(self) -> Decimal | None:
        if not self.bids or not self.asks:
            return None
        return self.asks[0].price - self.bids[0].price


class QuoteSide(BaseModel):
    model_config = ConfigDict(frozen=True)

    price: Decimal = Field(gt=Decimal("0"))
    size: Decimal = Field(gt=Decimal("0"))


class Quote(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str = Field(min_length=1)
    timestamp_ns: int = Field(ge=0)
    bid: QuoteSide | None = None
    ask: QuoteSide | None = None

    @model_validator(mode="after")
    def _validate_non_crossed(self) -> "Quote":
        if self.bid is not None and self.ask is not None:
            if self.bid.price >= self.ask.price:
                raise ValueError("bid price must be strictly less than ask price")
        return self


class QuoteDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str = Field(min_length=1)
    timestamp_ns: int = Field(ge=0)
    fair_value: Decimal = Field(gt=Decimal("0"))
    bid: QuoteSide | None = None
    ask: QuoteSide | None = None
    inventory: Decimal
    toxicity_score: float = Field(ge=0.0, le=1.0)
    risk_status: RiskStatus
    reason_codes: list[str] = Field(default_factory=list)


class Order(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    client_order_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    side: Side
    price: Decimal = Field(gt=Decimal("0"))
    size: Decimal = Field(gt=Decimal("0"))
    order_type: OrderType = OrderType.LIMIT
    status: OrderStatus = OrderStatus.NEW
    filled_size: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    exchange_order_id: str | None = None
    created_ns: int = Field(default=0, ge=0)
    updated_ns: int = Field(default=0, ge=0)

    @property
    def remaining_size(self) -> Decimal:
        return self.size - self.filled_size


class Fill(BaseModel):
    model_config = ConfigDict(frozen=True)

    fill_id: str = Field(min_length=1)
    client_order_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    side: Side
    price: Decimal = Field(gt=Decimal("0"))
    size: Decimal = Field(gt=Decimal("0"))
    fee: Decimal = Field(default=Decimal("0"))
    timestamp_ns: int = Field(default=0, ge=0)


class Position(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    symbol: str = Field(min_length=1)
    quantity: Decimal = Decimal("0")
    cash: Decimal = Decimal("0")
    realized_pnl: Decimal = Decimal("0")
    total_fees: Decimal = Decimal("0")
