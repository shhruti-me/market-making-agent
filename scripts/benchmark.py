import argparse

from market_maker.analytics import BenchmarkReport
from market_maker.config import load_settings, validate_settings
from market_maker.simulation import ReplayEngine, ScenarioGenerator


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark replay performance")
    parser.add_argument("--data", default="data/sample/events.jsonl")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--synthetic-events", type=int, default=0)
    args = parser.parse_args()

    settings = validate_settings(load_settings())
    engine = ReplayEngine(settings)

    if args.synthetic_events > 0:
        gen = ScenarioGenerator(seed=args.seed, symbol=settings.agent.symbol, tick_size=settings.agent.tick_size)
        events = gen.generate_mixed(n_events=args.synthetic_events)
        result = engine.run_events(events)
        dataset_name = f"synthetic:{args.synthetic_events}"
    else:
        result = engine.run_jsonl(args.data)
        dataset_name = args.data

    report = BenchmarkReport.build(result.metrics, seed=args.seed, dataset=dataset_name)
    print(BenchmarkReport.format_summary(report))


if __name__ == "__main__":
    main()
