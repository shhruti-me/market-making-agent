from decimal import Decimal

from market_maker.config import load_settings, validate_settings
from market_maker.simulation import ReplayEngine, ScenarioGenerator


def test_throughput_and_latency_1000_events():
    settings = validate_settings(load_settings())
    gen = ScenarioGenerator(seed=42, symbol=settings.agent.symbol, tick_size=settings.agent.tick_size)
    events = gen.generate_mixed(n_events=500)
    engine = ReplayEngine(settings)
    res = engine.run_events(events)

    assert res.metrics.events_processed == 1000
    assert res.metrics.limit_breaches == 0
    assert res.metrics.events_per_sec >= 500.0
    assert res.metrics.latency_p99_us < 5000.0
