from decimal import Decimal

from market_maker.config import RiskConfig
from market_maker.domain import Quote, QuoteSide, RiskStatus
from market_maker.risk import RiskManager


def _quote(bid_p="99.95", bid_s="5", ask_p="100.05", ask_s="5") -> Quote:
    return Quote(
        symbol="SAMPLE",
        timestamp_ns=1_000,
        bid=QuoteSide(price=Decimal(bid_p), size=Decimal(bid_s)) if bid_s else None,
        ask=QuoteSide(price=Decimal(ask_p), size=Decimal(ask_s)) if ask_s else None,
    )


def _risk_manager(**kwargs) -> RiskManager:
    defaults = dict(
        max_abs_inventory=Decimal("50"),
        max_order_size=Decimal("10"),
        max_open_orders_per_side=1,
        max_notional_exposure=Decimal("10000"),
        max_daily_loss=Decimal("500"),
        kill_switch_enabled=False,
    )
    defaults.update(kwargs)
    return RiskManager(RiskConfig(**defaults))


def test_risk_approves_valid_quote():
    rm = _risk_manager()
    res = rm.evaluate_quote(
        quote=_quote(),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("10"),
        reference_price=Decimal("100"),
        is_market_stale=False,
    )
    assert res.status == RiskStatus.APPROVED
    assert res.approved_quote.bid is not None
    assert res.approved_quote.ask is not None


def test_inventory_limit_blocks_increasing_side_only():
    rm = _risk_manager()
    res = rm.evaluate_quote(
        quote=_quote(bid_s="5", ask_s="5"),
        current_inventory=Decimal("48"),
        total_pnl=Decimal("0"),
        reference_price=Decimal("100"),
        is_market_stale=False,
    )
    assert res.status == RiskStatus.APPROVED
    assert res.approved_quote.bid is None
    assert res.approved_quote.ask is not None
    assert "BID_INVENTORY_LIMIT" in res.reason_codes


def test_open_orders_count_and_size_counted_toward_limit():
    rm = _risk_manager()
    res = rm.evaluate_quote(
        quote=_quote(bid_s="5", ask_s="5"),
        current_inventory=Decimal("40"),
        total_pnl=Decimal("0"),
        reference_price=Decimal("100"),
        is_market_stale=False,
        open_buy_size=Decimal("6"),
        open_buy_count=0,
    )
    assert res.approved_quote.bid is None
    assert "BID_INVENTORY_LIMIT" in res.reason_codes

    res_count = rm.evaluate_quote(
        quote=_quote(bid_s="5", ask_s="5"),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("0"),
        reference_price=Decimal("100"),
        is_market_stale=False,
        open_buy_count=1,
    )
    assert res_count.approved_quote.bid is None
    assert "BID_MAX_OPEN_ORDERS" in res_count.reason_codes


def test_stale_market_data_and_unknown_pnl_fail_closed():
    rm = _risk_manager()
    res_stale = rm.evaluate_quote(
        quote=_quote(),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("0"),
        reference_price=Decimal("100"),
        is_market_stale=True,
    )
    assert res_stale.status == RiskStatus.REJECTED
    assert res_stale.approved_quote.bid is None
    assert res_stale.approved_quote.ask is None

    res_no_ref = rm.evaluate_quote(
        quote=_quote(),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("0"),
        reference_price=None,
        is_market_stale=False,
    )
    assert res_no_ref.status == RiskStatus.REJECTED


def test_loss_limit_and_kill_switch_halt():
    rm = _risk_manager(max_daily_loss=Decimal("100"))
    res = rm.evaluate_quote(
        quote=_quote(),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("-100"),
        reference_price=Decimal("100"),
        is_market_stale=False,
    )
    assert res.status == RiskStatus.HALTED
    assert rm.kill_switch.is_active
    assert "DAILY_LOSS_LIMIT_BREACHED" in res.reason_codes

    rm.kill_switch.reset()
    assert not rm.kill_switch.is_active
    rm.kill_switch.trigger("OPERATOR")
    res2 = rm.evaluate_quote(
        quote=_quote(),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("50"),
        reference_price=Decimal("100"),
        is_market_stale=False,
    )
    assert res2.status == RiskStatus.HALTED
    assert "KILL_SWITCH_ACTIVE" in res2.reason_codes


def test_order_size_and_notional_limits():
    rm = _risk_manager(
        max_abs_inventory=Decimal("50"),
        max_order_size=Decimal("10"),
        max_notional_exposure=Decimal("1000"),
    )
    res_size = rm.evaluate_quote(
        quote=_quote(bid_s="15", ask_s="15"),
        current_inventory=Decimal("0"),
        total_pnl=Decimal("0"),
        reference_price=Decimal("100"),
        is_market_stale=False,
    )
    assert res_size.status == RiskStatus.REJECTED
    assert "BID_ORDER_SIZE_LIMIT" in res_size.reason_codes
    assert "ASK_ORDER_SIZE_LIMIT" in res_size.reason_codes

    res_notional = rm.evaluate_quote(
        quote=_quote(bid_s="5", ask_s="5"),
        current_inventory=Decimal("8"),
        total_pnl=Decimal("0"),
        reference_price=Decimal("100"),
        is_market_stale=False,
    )
    assert res_notional.approved_quote.bid is None
    assert "BID_NOTIONAL_LIMIT" in res_notional.reason_codes
    assert res_notional.approved_quote.ask is not None
