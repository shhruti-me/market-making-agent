from dataclasses import asdict
from decimal import Decimal
import uuid

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from market_maker import __version__
from market_maker.domain import MarketEvent
from market_maker.simulation import ReplayEngine, ScenarioGenerator


class KillSwitchRequest(BaseModel):
    enabled: bool
    reason: str = "API_OPERATOR"


class SimulationRunRequest(BaseModel):
    dataset: str = "data/sample/events.jsonl"
    seed: int = 42
    synthetic_events: int = 0


router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/ready")
def ready(request: Request) -> dict[str, bool]:
    if not getattr(request.app.state, "ready", False):
        raise HTTPException(status_code=503, detail="Agent not ready")
    return {"ready": True}


@router.post("/v1/market/events")
def ingest_market_event(event: MarketEvent, request: Request) -> dict[str, object]:
    agent = request.app.state.agent
    decision = agent.step(event)
    if decision is None:
        return {"accepted": False, "reason": "REJECTED_BY_MARKET_DATA"}
    return {"accepted": True, "reason": None}


@router.get("/v1/market/state")
def get_market_state(request: Request) -> dict[str, object]:
    snap = request.app.state.agent.last_snapshot
    if snap is None:
        return {"symbol": request.app.state.settings.agent.symbol, "snapshot": None}
    return {"symbol": snap.symbol, "snapshot": snap.model_dump(mode="json")}


@router.post("/v1/agent/step")
def agent_step(event: MarketEvent, request: Request) -> dict[str, object]:
    decision = request.app.state.agent.step(event)
    if decision is None:
        raise HTTPException(status_code=400, detail="Event rejected by market data handler")
    return decision.model_dump(mode="json")


@router.get("/v1/agent/quotes")
def get_agent_quotes(request: Request) -> dict[str, object]:
    orders = request.app.state.agent.order_manager.open_orders()
    return {"open_orders": [o.model_dump(mode="json") for o in orders]}


@router.post("/v1/orders/{order_id}/cancel")
def cancel_order(order_id: str, request: Request) -> dict[str, object]:
    agent = request.app.state.agent
    res = agent.execution.cancel_order(order_id)
    if res.cancelled and agent.order_manager.get(order_id) is not None:
        agent.order_manager.on_cancel(order_id, 0)
    return {
        "client_order_id": res.client_order_id,
        "cancelled": res.cancelled,
        "status": res.status.value,
        "reason": res.reason,
    }


@router.post("/v1/simulation/run")
def run_simulation(body: SimulationRunRequest, request: Request) -> dict[str, str]:
    settings = request.app.state.settings
    engine = ReplayEngine(settings)
    if body.synthetic_events > 0:
        gen = ScenarioGenerator(
            seed=body.seed,
            symbol=settings.agent.symbol,
            tick_size=settings.agent.tick_size,
        )
        result = engine.run_events(gen.generate_mixed(n_events=body.synthetic_events))
    else:
        result = engine.run_jsonl(body.dataset)
    run_id = uuid.uuid4().hex[:12]
    request.app.state.simulations[run_id] = asdict(result.metrics)
    return {"run_id": run_id}


@router.get("/v1/simulation/{run_id}/metrics")
def get_simulation_metrics(run_id: str, request: Request) -> dict[str, object]:
    metrics = request.app.state.simulations.get(run_id)
    if metrics is None:
        raise HTTPException(status_code=404, detail="Simulation run not found")
    return metrics


@router.post("/v1/controls/kill-switch")
def control_kill_switch(body: KillSwitchRequest, request: Request) -> dict[str, object]:
    agent = request.app.state.agent
    if body.enabled:
        agent.risk_manager.kill_switch.trigger(body.reason)
        for order in agent.order_manager.open_orders():
            res = agent.execution.cancel_order(order.client_order_id)
            if res.cancelled:
                agent.order_manager.on_cancel(order.client_order_id, order.updated_ns)
    else:
        agent.risk_manager.kill_switch.reset()
    return {
        "kill_switch_active": agent.risk_manager.kill_switch.is_active,
        "reason": agent.risk_manager.kill_switch.reason,
    }
