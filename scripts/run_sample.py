import argparse
from pathlib import Path

from market_maker.analytics import BenchmarkReport
from market_maker.config import load_settings, validate_settings
from market_maker.simulation import ReplayEngine, ScenarioGenerator


def main() -> None:
    parser = argparse.ArgumentParser(description="Run sample replay")
    parser.add_argument("--data", default="data/sample/events.jsonl")
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()

    settings = validate_settings(load_settings())
    data_path = Path(args.data)
    if args.generate or not data_path.exists():
        gen = ScenarioGenerator(seed=settings.simulation.seed, symbol=settings.agent.symbol, tick_size=settings.agent.tick_size)
        ReplayEngine.save_events_jsonl(gen.generate_mixed(n_events=300), data_path)

    engine = ReplayEngine(settings)
    result = engine.run_jsonl(data_path)
    report = BenchmarkReport.build(
        metrics=result.metrics,
        seed=settings.simulation.seed,
        dataset=str(data_path),
    )
    print(BenchmarkReport.format_summary(report))


if __name__ == "__main__":
    main()
