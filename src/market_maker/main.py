import argparse
import asyncio
from pathlib import Path
import time

import uvicorn

from market_maker.analytics import BenchmarkReport, RunMetrics
from market_maker.api import create_app
from market_maker.config import Settings, load_settings, validate_settings
from market_maker.domain import MarketEvent
from market_maker.observability import get_logger
from market_maker.simulation import MarketMakerAgent, ReplayEngine


class AsyncSingleWriterRunner:
    def __init__(self, settings: Settings, queue_maxsize: int = 1024) -> None:
        self._settings = settings
        self._queue: asyncio.Queue[MarketEvent | None] = asyncio.Queue(maxsize=queue_maxsize)
        self._agent = MarketMakerAgent(settings)

    @property
    def agent(self) -> MarketMakerAgent:
        return self._agent

    async def run_events(self, events: list[MarketEvent]) -> RunMetrics:
        t0 = time.perf_counter_ns()

        async def _producer() -> None:
            for ev in events:
                await self._queue.put(ev)
            await self._queue.put(None)

        async def _consumer() -> None:
            while True:
                ev = await self._queue.get()
                if ev is None:
                    self._queue.task_done()
                    break
                self._agent.step(ev)
                self._queue.task_done()

        await asyncio.gather(_producer(), _consumer())
        elapsed_s = max(1e-9, (time.perf_counter_ns() - t0) / 1_000_000_000.0)
        return self._agent.metrics.finalize(elapsed_seconds=elapsed_s)


def run_replay(
    settings: Settings,
    data_path: str | Path,
    out_decisions: str | Path | None = None,
) -> RunMetrics:
    engine = ReplayEngine(settings)
    result = engine.run_jsonl(data_path)
    if out_decisions is not None:
        result.recorder.to_jsonl(out_decisions)
    if result.metrics.limit_breaches > 0:
        raise RuntimeError(f"Invariant violation: {result.metrics.limit_breaches} limit breaches")
    report = BenchmarkReport.build(
        metrics=result.metrics,
        seed=settings.simulation.seed,
        dataset=str(data_path),
    )
    print(BenchmarkReport.format_summary(report))
    return result.metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Yubi Adversarial Market-Making Agent")
    parser.add_argument("--mode", choices=["replay", "api"], default="replay")
    parser.add_argument("--data", default="data/sample/events.jsonl")
    parser.add_argument("--config", default="config/default.yaml")
    parser.add_argument("--risk-config", default="config/risk_limits.yaml")
    parser.add_argument("--out-decisions", default=None)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    logger = get_logger()
    settings = validate_settings(load_settings(args.config, args.risk_config))

    if args.mode == "replay":
        logger.info("Starting replay on %s", args.data)
        run_replay(settings, args.data, args.out_decisions)
    else:
        logger.info("Starting local API on %s:%d", args.host, args.port)
        app = create_app(settings)
        uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
