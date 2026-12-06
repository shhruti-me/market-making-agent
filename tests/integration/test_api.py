import asyncio
from decimal import Decimal

from fastapi.testclient import TestClient

from market_maker.api import create_app
from market_maker.config import load_settings, validate_settings
from market_maker.main import AsyncSingleWriterRunner
from market_maker.simulation import ScenarioGenerator


def test_api_endpoints_and_kill_switch():
    settings = validate_settings(load_settings())
    app = create_app(settings)
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/ready").json() == {"ready": True}

    gen = ScenarioGenerator(seed=42, symbol="SAMPLE", tick_size=Decimal("0.01"))
    events = gen.generate_mixed(n_events=5)

    r_ingest = client.post("/v1/market/events", json=events[0].model_dump(mode="json"))
    assert r_ingest.status_code == 200
    assert r_ingest.json()["accepted"] is True

    r_state = client.get("/v1/market/state")
    assert r_state.status_code == 200
    assert r_state.json()["snapshot"] is not None

    r_step = client.post("/v1/agent/step", json=events[2].model_dump(mode="json"))
    assert r_step.status_code == 200
    assert r_step.json()["risk_status"] == "APPROVED"

    r_quotes = client.get("/v1/agent/quotes")
    assert r_quotes.status_code == 200
    assert len(r_quotes.json()["open_orders"]) >= 1

    r_ks = client.post("/v1/controls/kill-switch", json={"enabled": True, "reason": "TEST"})
    assert r_ks.status_code == 200
    assert r_ks.json()["kill_switch_active"] is True
    assert client.get("/v1/agent/quotes").json()["open_orders"] == []

    r_sim = client.post("/v1/simulation/run", json={"synthetic_events": 20, "seed": 42})
    assert r_sim.status_code == 200
    run_id = r_sim.json()["run_id"]
    r_metrics = client.get(f"/v1/simulation/{run_id}/metrics")
    assert r_metrics.status_code == 200
    assert r_metrics.json()["events_processed"] == 40


def test_async_single_writer_runner():
    settings = validate_settings(load_settings())
    gen = ScenarioGenerator(seed=11, symbol="SAMPLE", tick_size=Decimal("0.01"))
    events = gen.generate_mixed(n_events=30)
    runner = AsyncSingleWriterRunner(settings)
    metrics = asyncio.run(runner.run_events(events))
    assert metrics.events_processed == 60
    assert metrics.limit_breaches == 0
