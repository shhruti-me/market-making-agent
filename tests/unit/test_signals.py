from decimal import Decimal

from market_maker.domain import BookLevel, MarketSnapshot, Side, TradePrint
from market_maker.signals import (
    FairValueModel,
    ImbalanceEstimator,
    ToxicityModel,
    VolatilityEstimator,
)


def _snap(
    bid_p: str = "99.90",
    bid_s: str = "100",
    ask_p: str = "100.10",
    ask_s: str = "100",
    ts: int = 1_000_000_000,
) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="SAMPLE",
        timestamp_ns=ts,
        sequence=1,
        bids=[BookLevel(price=Decimal(bid_p), size=Decimal(bid_s))],
        asks=[BookLevel(price=Decimal(ask_p), size=Decimal(ask_s))],
    )


def test_fair_value_mid_and_microprice_blend():
    fv = FairValueModel(microprice_weight=1.0)
    snap = _snap(bid_p="99.90", bid_s="300", ask_p="100.10", ask_s="100")
    est = fv.estimate(snap)
    assert est == Decimal("100.05")

    fv_mid = FairValueModel(microprice_weight=0.0)
    assert fv_mid.estimate(snap) == Decimal("100.00")

    one_sided = MarketSnapshot(
        symbol="SAMPLE",
        timestamp_ns=1,
        sequence=1,
        bids=[BookLevel(price=Decimal("99.90"), size=Decimal("10"))],
        asks=[],
    )
    assert fv.estimate(one_sided) is None


def test_volatility_estimator_causal_updates():
    vol = VolatilityEstimator(decay=0.9)
    assert vol.update(Decimal("100.00")) == 0.0
    v1 = vol.update(Decimal("101.00"))
    assert v1 > 0.0
    v2 = vol.update(Decimal("101.00"))
    assert v2 < v1


def test_imbalance_estimator_book_and_trades():
    imb = ImbalanceEstimator(window_ms=1000)
    assert imb.book_imbalance(_snap(bid_s="100", ask_s="100")) == 0.0
    assert imb.book_imbalance(_snap(bid_s="300", ask_s="100")) == 0.5
    assert imb.book_imbalance(_snap(bid_s="100", ask_s="300")) == -0.5

    imb.record_trade(TradePrint(price=Decimal("100"), size=Decimal("10"), side=Side.BUY), 1_000_000_000)
    imb.record_trade(TradePrint(price=Decimal("100"), size=Decimal("10"), side=Side.BUY), 1_100_000_000)
    ti, intensity = imb.trade_imbalance(1_200_000_000)
    assert ti == 1.0
    assert intensity == 2.0

    ti_pruned, intensity_pruned = imb.trade_imbalance(3_000_000_000)
    assert ti_pruned == 0.0
    assert intensity_pruned == 0.0


def test_toxicity_markout_and_hysteresis():
    tox = ToxicityModel(
        pause_threshold=0.7,
        resume_threshold=0.4,
        cooldown_ms=500,
        markout_horizon_ms=100,
    )
    tox.record_fill("f1", Side.BUY, Decimal("100.00"), 1_000_000_000)
    tox.update_markouts(Decimal("99.00"), 1_200_000_000)
    assert tox.adverse_markout_ewma > 0.0

    high_score = tox.evaluate(
        snapshot=_snap(ts=1_200_000_000),
        volatility=0.01,
        book_imbalance=1.0,
        trade_imbalance=1.0,
        trade_intensity=10.0,
        now_ns=1_200_000_000,
    )
    assert 0.0 <= high_score <= 1.0
    assert high_score >= 0.7
    assert tox.is_paused

    tox._adverse_markout_ewma = 0.0
    mid_score = tox.evaluate(
        snapshot=_snap(ts=1_300_000_000),
        volatility=0.0,
        book_imbalance=0.0,
        trade_imbalance=0.0,
        trade_intensity=0.0,
        now_ns=1_300_000_000,
    )
    assert mid_score == 0.0
    assert tox.is_paused

    tox.evaluate(
        snapshot=_snap(ts=1_800_000_000),
        volatility=0.0,
        book_imbalance=0.0,
        trade_imbalance=0.0,
        trade_intensity=0.0,
        now_ns=1_800_000_000,
    )
    assert not tox.is_paused
