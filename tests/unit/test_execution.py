from decimal import Decimal

from market_maker.domain import BookLevel, MarketSnapshot, OrderStatus, Side, TradePrint
from market_maker.execution import OrderManager, SimulatedExchange


def test_order_manager_unique_ids_and_lifecycle():
    om = OrderManager(prefix="test")
    o1 = om.create_order("SAMPLE", Side.BUY, Decimal("99.95"), Decimal("10"), 100)
    o2 = om.create_order("SAMPLE", Side.SELL, Decimal("100.05"), Decimal("10"), 100)
    assert o1.client_order_id != o2.client_order_id
    assert om.open_count_by_side(Side.BUY) == 1
    assert om.open_size_by_side(Side.BUY) == Decimal("10")

    om.on_ack(o1.client_order_id, "ex-1", 110)
    assert o1.status == OrderStatus.OPEN

    om.on_cancel(o2.client_order_id, 120)
    assert o2.status == OrderStatus.CANCELLED
    assert om.open_count_by_side(Side.SELL) == 0


def test_simulated_exchange_matching_partial_fill_and_cancel_race():
    om = OrderManager()
    ex = SimulatedExchange(fee_per_unit=Decimal("0.01"))

    buy_order = om.create_order("SAMPLE", Side.BUY, Decimal("100.00"), Decimal("10"), 100)
    ack = ex.submit_order(buy_order)
    assert ack.accepted
    om.on_ack(buy_order.client_order_id, ack.exchange_order_id, 101)

    dup_ack = ex.submit_order(buy_order)
    assert not dup_ack.accepted

    snap1 = MarketSnapshot(
        symbol="SAMPLE",
        timestamp_ns=200,
        sequence=1,
        bids=[BookLevel(price=Decimal("99.90"), size=Decimal("20"))],
        asks=[BookLevel(price=Decimal("100.00"), size=Decimal("4"))],
    )
    fills1 = ex.match_snapshot(snap1)
    assert len(fills1) == 1
    assert fills1[0].size == Decimal("4")
    assert fills1[0].fee == Decimal("0.04")
    assert om.on_fill(fills1[0])
    assert om.on_fill(fills1[0]) is False
    assert buy_order.status == OrderStatus.PARTIALLY_FILLED

    snap2 = MarketSnapshot(
        symbol="SAMPLE",
        timestamp_ns=300,
        sequence=2,
        bids=[BookLevel(price=Decimal("99.90"), size=Decimal("20"))],
        asks=[BookLevel(price=Decimal("100.05"), size=Decimal("20"))],
        last_trade=TradePrint(price=Decimal("99.98"), size=Decimal("10"), side=Side.SELL),
    )
    fills2 = ex.match_snapshot(snap2)
    assert len(fills2) == 1
    assert fills2[0].size == Decimal("6")
    om.on_fill(fills2[0])
    assert buy_order.status == OrderStatus.FILLED

    cancel_res = ex.cancel_order(buy_order.client_order_id)
    assert not cancel_res.cancelled
    assert cancel_res.status == OrderStatus.FILLED
    assert ex.reconcile_open_orders() == []
