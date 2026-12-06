from decimal import Decimal

from market_maker.config import load_settings, validate_settings
from market_maker.simulation import ReplayEngine, ScenarioGenerator


def test_deterministic_replay_end_to_end(tmp_path):
    settings = validate_settings(load_settings())
    gen = ScenarioGenerator(seed=42, symbol=settings.agent.symbol, tick_size=settings.agent.tick_size)
    events = gen.generate_mixed(n_events=100)
    jsonl_path = tmp_path / "events.jsonl"
    ReplayEngine.save_events_jsonl(events, jsonl_path)

    engine = ReplayEngine(settings)
    res1 = engine.run_jsonl(jsonl_path)
    res2 = engine.run_jsonl(jsonl_path)

    assert res1.metrics.events_processed == 200
    assert res1.metrics.accepted_events == 200
    assert res1.metrics.limit_breaches == 0
    assert res1.metrics.net_pnl == res2.metrics.net_pnl
    assert res1.metrics.fills_count == res2.metrics.fills_count
    assert len(res1.recorder.records) == 200
    assert abs(res1.position_book.quantity) <= settings.risk.max_abs_inventory
    assert res1.metrics.latency_p99_us >= 0.0

    audit_path = tmp_path / "decisions.jsonl"
    res1.recorder.to_jsonl(audit_path)
    assert audit_path.exists()
