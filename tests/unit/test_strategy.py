from decimal import Decimal

from market_maker.config import AgentConfig, RiskConfig, StrategyConfig
from market_maker.signals import SignalBundle
from market_maker.strategy import MarketMakingStrategy, QuoteSizer, SpreadModel


def _make_strategy() -> MarketMakingStrategy:
    return MarketMakingStrategy(
        agent_config=AgentConfig(symbol="SAMPLE", tick_size=Decimal("0.01"), lot_size=Decimal("1")),
        strategy_config=StrategyConfig(
            base_half_spread_ticks=2,
            volatility_spread_multiplier=1.0,
            inventory_skew_coefficient=0.1,
            toxicity_spread_multiplier=1.5,
            max_quote_size=Decimal("10"),
        ),
        risk_config=RiskConfig(max_abs_inventory=Decimal("50"), max_order_size=Decimal("10")),
    )


def test_spread_model_widens_with_vol_and_toxicity():
    sm = SpreadModel(tick_size=Decimal("0.01"), base_half_spread_ticks=2)
    base = sm.compute_half_spread(Decimal("100.00"), volatility=0.0, toxicity_score=0.0)
    high_vol = sm.compute_half_spread(Decimal("100.00"), volatility=0.01, toxicity_score=0.0)
    high_tox = sm.compute_half_spread(Decimal("100.00"), volatility=0.0, toxicity_score=0.8)
    assert base == Decimal("0.02")
    assert high_vol > base
    assert high_tox > base


def test_quote_sizer_skews_and_caps_at_limits():
    sizer = QuoteSizer(
        max_quote_size=Decimal("10"),
        max_abs_inventory=Decimal("50"),
        lot_size=Decimal("1"),
    )
    b0, a0 = sizer.compute_sizes(Decimal("0"), toxicity_score=0.0)
    assert b0 == Decimal("10") and a0 == Decimal("10")

    b_long, a_long = sizer.compute_sizes(Decimal("25"), toxicity_score=0.0)
    assert b_long < a_long

    b_max, a_max = sizer.compute_sizes(Decimal("50"), toxicity_score=0.0)
    assert b_max == Decimal("0")
    assert a_max == Decimal("10")

    b_min, a_min = sizer.compute_sizes(Decimal("-50"), toxicity_score=0.0)
    assert b_min == Decimal("10")
    assert a_min == Decimal("0")


def test_strategy_quoting_and_inventory_skew():
    strat = _make_strategy()
    neutral_sig = SignalBundle(
        fair_value=Decimal("100.00"),
        volatility=0.01,
        book_imbalance=0.0,
        trade_imbalance=0.0,
        toxicity_score=0.1,
        is_toxic_paused=False,
    )
    out_neutral = strat.compute_quote(neutral_sig, Decimal("0"), timestamp_ns=1_000)
    assert out_neutral.quote.bid is not None and out_neutral.quote.ask is not None
    assert out_neutral.quote.bid.price < out_neutral.quote.ask.price
    assert out_neutral.reservation_price == Decimal("100.00")

    out_long = strat.compute_quote(neutral_sig, Decimal("20"), timestamp_ns=2_000)
    assert out_long.reservation_price < Decimal("100.00")
    assert out_long.quote.bid.size < out_long.quote.ask.size

    out_short = strat.compute_quote(neutral_sig, Decimal("-20"), timestamp_ns=3_000)
    assert out_short.reservation_price > Decimal("100.00")
    assert out_short.quote.ask.size < out_short.quote.bid.size


def test_strategy_pauses_on_missing_fair_value_or_toxicity():
    strat = _make_strategy()
    no_fv = SignalBundle(
        fair_value=None,
        volatility=0.0,
        book_imbalance=0.0,
        trade_imbalance=0.0,
        toxicity_score=0.0,
        is_toxic_paused=False,
    )
    out1 = strat.compute_quote(no_fv, Decimal("0"), timestamp_ns=1_000)
    assert out1.quote.bid is None and out1.quote.ask is None
    assert "NO_FAIR_VALUE" in out1.reason_codes

    paused = SignalBundle(
        fair_value=Decimal("100.00"),
        volatility=0.02,
        book_imbalance=0.9,
        trade_imbalance=0.9,
        toxicity_score=0.9,
        is_toxic_paused=True,
    )
    out2 = strat.compute_quote(paused, Decimal("0"), timestamp_ns=2_000)
    assert out2.quote.bid is None and out2.quote.ask is None
    assert "TOXICITY_PAUSE" in out2.reason_codes
