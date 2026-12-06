from decimal import Decimal
import random

from market_maker.config import AgentConfig, RiskConfig, StrategyConfig
from market_maker.domain import Fill, RiskStatus, Side
from market_maker.portfolio import PositionBook
from market_maker.risk import RiskManager
from market_maker.signals import SignalBundle
from market_maker.strategy import MarketMakingStrategy


def test_property_randomized_quotes_and_risk_invariants():
    rng = random.Random(12345)
    agent_cfg = AgentConfig(symbol="SAMPLE", tick_size=Decimal("0.01"), lot_size=Decimal("1"))
    strat_cfg = StrategyConfig()
    risk_cfg = RiskConfig(max_abs_inventory=Decimal("50"), max_order_size=Decimal("10"))
    strategy = MarketMakingStrategy(agent_cfg, strat_cfg, risk_cfg)
    risk = RiskManager(risk_cfg)

    for step in range(200):
        inv = Decimal(rng.randint(-60, 60))
        fv = Decimal(str(round(rng.uniform(50.0, 200.0), 4)))
        vol = rng.uniform(0.0, 0.05)
        tox = rng.uniform(0.0, 1.0)
        sig = SignalBundle(
            fair_value=fv,
            volatility=vol,
            book_imbalance=rng.uniform(-1.0, 1.0),
            trade_imbalance=rng.uniform(-1.0, 1.0),
            toxicity_score=tox,
            is_toxic_paused=(tox >= strat_cfg.toxicity_pause_threshold),
        )
        out = strategy.compute_quote(sig, inv, timestamp_ns=step * 1000)
        q = out.quote
        if q.bid is not None and q.ask is not None:
            assert q.bid.price < q.ask.price
        if q.bid is not None:
            assert q.bid.size > 0
            assert q.bid.price > 0
        if q.ask is not None:
            assert q.ask.size > 0
            assert q.ask.price > 0

        res = risk.evaluate_quote(
            quote=q,
            current_inventory=inv,
            total_pnl=Decimal("0"),
            reference_price=fv,
            is_market_stale=False,
        )
        if res.status == RiskStatus.APPROVED:
            if res.approved_quote.bid is not None:
                assert abs(inv + res.approved_quote.bid.size) <= risk_cfg.max_abs_inventory
            if res.approved_quote.ask is not None:
                assert abs(inv - res.approved_quote.ask.size) <= risk_cfg.max_abs_inventory


def test_property_duplicate_fills_never_double_count():
    rng = random.Random(99)
    book = PositionBook("SAMPLE")
    seen: list[Fill] = []
    for i in range(50):
        f = Fill(
            fill_id=f"f-{i}",
            client_order_id=f"o-{i}",
            symbol="SAMPLE",
            side=Side.BUY if rng.random() < 0.5 else Side.SELL,
            price=Decimal(str(round(rng.uniform(95.0, 105.0), 2))),
            size=Decimal(rng.randint(1, 5)),
            fee=Decimal("0.01"),
            timestamp_ns=i * 100,
        )
        assert book.apply_fill(f) is True
        seen.append(f)
        qty_snapshot = book.quantity
        cash_snapshot = book.position.cash
        assert book.apply_fill(rng.choice(seen)) is False
        assert book.quantity == qty_snapshot
        assert book.position.cash == cash_snapshot
