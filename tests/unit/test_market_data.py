from decimal import Decimal

from market_maker.config import MarketDataConfig
from market_maker.domain import BookLevel, EventType, MarketEvent, Side, TradePrint
from market_maker.market_data import MarketDataHandler


def _make_handler(max_staleness_ms: int = 500) -> MarketDataHandler:
    return MarketDataHandler(
        symbol="SAMPLE",
        config=MarketDataConfig(
            max_staleness_ms=max_staleness_ms,
            require_monotonic_sequence=True,
        ),
    )


def test_snapshot_and_delta_sorting_and_removal():
    handler = _make_handler()
    snap_ev = MarketEvent(
        event_id="e1",
        symbol="SAMPLE",
        event_type=EventType.BOOK_SNAPSHOT,
        timestamp_ns=1_000_000_000,
        sequence=1,
        bids=[
            BookLevel(price=Decimal("99.90"), size=Decimal("50")),
            BookLevel(price=Decimal("99.95"), size=Decimal("100")),
        ],
        asks=[
            BookLevel(price=Decimal("100.10"), size=Decimal("40")),
            BookLevel(price=Decimal("100.05"), size=Decimal("80")),
        ],
    )
    res1 = handler.on_event(snap_ev)
    assert res1.accepted
    assert res1.snapshot.best_bid.price == Decimal("99.95")
    assert res1.snapshot.best_ask.price == Decimal("100.05")
    assert res1.snapshot.mid_price == Decimal("100.00")

    delta_ev = MarketEvent(
        event_id="e2",
        symbol="SAMPLE",
        event_type=EventType.BOOK_DELTA,
        timestamp_ns=1_010_000_000,
        sequence=2,
        bids=[BookLevel(price=Decimal("99.95"), size=Decimal("0"))],
        asks=[BookLevel(price=Decimal("100.04"), size=Decimal("25"))],
    )
    res2 = handler.on_event(delta_ev)
    assert res2.accepted
    assert res2.snapshot.best_bid.price == Decimal("99.90")
    assert res2.snapshot.best_ask.price == Decimal("100.04")


def test_trade_event_updates_last_trade():
    handler = _make_handler()
    ev = MarketEvent(
        event_id="t1",
        symbol="SAMPLE",
        event_type=EventType.TRADE,
        timestamp_ns=1_000_000_000,
        sequence=1,
        trade=TradePrint(price=Decimal("100.00"), size=Decimal("10"), side=Side.BUY),
    )
    res = handler.on_event(ev)
    assert res.accepted
    assert res.snapshot.last_trade is not None
    assert res.snapshot.last_trade.price == Decimal("100.00")


def test_rejects_crossed_snapshot_and_atomic_crossed_delta():
    handler = _make_handler()
    crossed = MarketEvent(
        event_id="c1",
        symbol="SAMPLE",
        event_type=EventType.BOOK_SNAPSHOT,
        timestamp_ns=1_000_000_000,
        sequence=1,
        bids=[BookLevel(price=Decimal("100.05"), size=Decimal("10"))],
        asks=[BookLevel(price=Decimal("100.05"), size=Decimal("10"))],
    )
    res_c = handler.on_event(crossed)
    assert not res_c.accepted

    valid = MarketEvent(
        event_id="v1",
        symbol="SAMPLE",
        event_type=EventType.BOOK_SNAPSHOT,
        timestamp_ns=1_000_000_000,
        sequence=1,
        bids=[BookLevel(price=Decimal("99.95"), size=Decimal("10"))],
        asks=[BookLevel(price=Decimal("100.05"), size=Decimal("10"))],
    )
    assert handler.on_event(valid).accepted

    bad_delta = MarketEvent(
        event_id="bd1",
        symbol="SAMPLE",
        event_type=EventType.BOOK_DELTA,
        timestamp_ns=1_010_000_000,
        sequence=2,
        bids=[BookLevel(price=Decimal("100.10"), size=Decimal("10"))],
    )
    res_bd = handler.on_event(bad_delta)
    assert not res_bd.accepted
    assert res_bd.reason == "CROSSED_OR_LOCKED_BOOK"
    assert handler.book.snapshot().best_bid.price == Decimal("99.95")


def test_sequence_duplicate_out_of_order_and_gap():
    handler = _make_handler()
    e1 = MarketEvent(
        event_id="e1",
        symbol="SAMPLE",
        event_type=EventType.BOOK_SNAPSHOT,
        timestamp_ns=1_000_000_000,
        sequence=10,
        bids=[BookLevel(price=Decimal("99.95"), size=Decimal("10"))],
        asks=[],
    )
    assert handler.on_event(e1).accepted

    dup = e1.model_copy(update={"event_id": "e1-dup"})
    res_dup = handler.on_event(dup)
    assert not res_dup.accepted
    assert res_dup.reason == "DUPLICATE_SEQUENCE"

    ooo_seq = e1.model_copy(update={"event_id": "e0", "sequence": 9, "timestamp_ns": 1_010_000_000})
    res_ooo = handler.on_event(ooo_seq)
    assert not res_ooo.accepted
    assert res_ooo.reason == "OUT_OF_ORDER_SEQUENCE"

    gap = e1.model_copy(update={"event_id": "e12", "sequence": 12, "timestamp_ns": 1_020_000_000})
    res_gap = handler.on_event(gap)
    assert res_gap.accepted
    assert res_gap.sequence_gap


def test_staleness_and_invalid_symbol():
    handler = _make_handler(max_staleness_ms=500)
    assert handler.is_stale(1_000_000_000)

    wrong_sym = MarketEvent(
        event_id="w1",
        symbol="OTHER",
        event_type=EventType.BOOK_SNAPSHOT,
        timestamp_ns=1_000_000_000,
        sequence=1,
    )
    assert not handler.on_event(wrong_sym).accepted

    stale_ev = MarketEvent(
        event_id="s1",
        symbol="SAMPLE",
        event_type=EventType.BOOK_SNAPSHOT,
        timestamp_ns=1_000_000_000,
        sequence=1,
    )
    res_stale = handler.on_event(stale_ev, current_timestamp_ns=1_600_000_000)
    assert not res_stale.accepted
    assert res_stale.reason == "STALE_EVENT"

    fresh_res = handler.on_event(stale_ev, current_timestamp_ns=1_200_000_000)
    assert fresh_res.accepted
    assert not handler.is_stale(1_400_000_000)
    assert handler.is_stale(1_600_000_000)
