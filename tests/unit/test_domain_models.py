from decimal import Decimal
import pytest
from pydantic import ValidationError

from market_maker.domain import (
    BookLevel,
    EventType,
    Fill,
    MarketEvent,
    MarketSnapshot,
    Order,
    OrderStatus,
    Position,
    Quote,
    QuoteDecision,
    QuoteSide,
    RiskStatus,
    Side,
    TradePrint,
)


def test_market_snapshot_mid_and_spread():
    snap = MarketSnapshot(
        symbol="SAMPLE",
        timestamp_ns=1_000_000,
        sequence=1,
        bids=[BookLevel(price=Decimal("99.95"), size=Decimal("100"))],
        asks=[BookLevel(price=Decimal("100.05"), size=Decimal("80"))],
    )
    assert snap.best_bid.price == Decimal("99.95")
    assert snap.best_ask.price == Decimal("100.05")
    assert snap.mid_price == Decimal("100.00")
    assert snap.spread == Decimal("0.10")


def test_market_snapshot_one_sided_returns_none():
    snap = MarketSnapshot(
        symbol="SAMPLE",
        timestamp_ns=1_000_000,
        sequence=1,
        bids=[BookLevel(price=Decimal("99.95"), size=Decimal("100"))],
        asks=[],
    )
    assert snap.mid_price is None
    assert snap.spread is None


def test_quote_rejects_crossed_or_locked():
    with pytest.raises(ValidationError):
        Quote(
            symbol="SAMPLE",
            timestamp_ns=1_000,
            bid=QuoteSide(price=Decimal("100.00"), size=Decimal("5")),
            ask=QuoteSide(price=Decimal("100.00"), size=Decimal("5")),
        )
    with pytest.raises(ValidationError):
        Quote(
            symbol="SAMPLE",
            timestamp_ns=1_000,
            bid=QuoteSide(price=Decimal("100.05"), size=Decimal("5")),
            ask=QuoteSide(price=Decimal("100.00"), size=Decimal("5")),
        )


def test_quote_allows_one_sided():
    q = Quote(
        symbol="SAMPLE",
        timestamp_ns=1_000,
        bid=QuoteSide(price=Decimal("99.95"), size=Decimal("5")),
        ask=None,
    )
    assert q.bid is not None
    assert q.ask is None


def test_order_remaining_size():
    order = Order(
        client_order_id="ord-1",
        symbol="SAMPLE",
        side=Side.BUY,
        price=Decimal("99.95"),
        size=Decimal("10"),
        filled_size=Decimal("4"),
        status=OrderStatus.PARTIALLY_FILLED,
    )
    assert order.remaining_size == Decimal("6")


def test_event_fill_position_and_decision_models():
    event = MarketEvent(
        event_id="ev-1",
        symbol="SAMPLE",
        event_type=EventType.TRADE,
        timestamp_ns=10,
        sequence=1,
        trade=TradePrint(price=Decimal("100.00"), size=Decimal("2"), side=Side.BUY),
    )
    fill = Fill(
        fill_id="fill-1",
        client_order_id="ord-1",
        symbol="SAMPLE",
        side=Side.BUY,
        price=Decimal("99.95"),
        size=Decimal("2"),
    )
    pos = Position(symbol="SAMPLE")
    decision = QuoteDecision(
        symbol="SAMPLE",
        timestamp_ns=10,
        fair_value=Decimal("100.00"),
        bid=QuoteSide(price=Decimal("99.98"), size=Decimal("5")),
        ask=QuoteSide(price=Decimal("100.02"), size=Decimal("5")),
        inventory=Decimal("0"),
        toxicity_score=0.1,
        risk_status=RiskStatus.APPROVED,
        reason_codes=["OK"],
    )
    assert event.sequence == 1
    assert fill.size == Decimal("2")
    assert pos.quantity == Decimal("0")
    assert decision.risk_status == RiskStatus.APPROVED
