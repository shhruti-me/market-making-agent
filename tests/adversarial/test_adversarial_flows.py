from decimal import Decimal

from market_maker.config import load_settings, validate_settings
from market_maker.domain import Side
from market_maker.simulation import ReplayEngine, ScenarioGenerator


def test_toxic_burst_never_breaches_inventory_and_detects_toxicity():
    settings = validate_settings(load_settings())
    gen = ScenarioGenerator(seed=7, symbol=settings.agent.symbol, tick_size=settings.agent.tick_size)
    events = gen.generate_toxic_burst(n_steps=80, direction=Side.BUY)

    engine = ReplayEngine(settings)
    res = engine.run_events(events)

    assert res.metrics.limit_breaches == 0
    assert abs(res.position_book.quantity) <= settings.risk.max_abs_inventory
    max_tox = max(r.toxicity_score for r in res.recorder.records)
    assert max_tox > 0.5
