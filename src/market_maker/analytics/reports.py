from dataclasses import asdict
import json
import platform
from typing import Any

from market_maker.analytics.metrics import RunMetrics


class BenchmarkReport:
    @staticmethod
    def build(metrics: RunMetrics, seed: int, dataset: str) -> dict[str, Any]:
        return {
            "environment": {
                "python": platform.python_version(),
                "os": f"{platform.system()} {platform.release()}",
                "seed": seed,
                "dataset": dataset,
            },
            "metrics": asdict(metrics),
        }

    @staticmethod
    def format_summary(report: dict[str, Any]) -> str:
        env = report["environment"]
        m = report["metrics"]
        lines = [
            f"Dataset: {env['dataset']} | Seed: {env['seed']} | Python: {env['python']}",
            (
                f"Events: {m['events_processed']} (accepted={m['accepted_events']}, "
                f"rejected={m['rejected_events']}) | Rate: {m['events_per_sec']} ev/s"
            ),
            (
                f"Quotes: {m['quotes_submitted']} | Fills: {m['fills_count']} | "
                f"Volume: {m['total_volume']} | FillRate: {m['fill_rate']}"
            ),
            (
                f"NetPnL: {m['net_pnl']} (realized={m['realized_pnl']}, "
                f"unrealized={m['unrealized_pnl']}, fees={m['total_fees']})"
            ),
            (
                f"MaxDD: {m['max_drawdown']} | MaxInv: {m['max_abs_inventory']} "
                f"(util={m['inventory_utilization']}, breaches={m['limit_breaches']})"
            ),
            (
                f"SpreadCap: {m['spread_capture_avg']} | Markout1s(bps): {m['markout_1s_bps']} | "
                f"SharpeLike: {m['sharpe_like']}"
            ),
            (
                f"Latency(us): p50={m['latency_p50_us']} p95={m['latency_p95_us']} "
                f"p99={m['latency_p99_us']}"
            ),
        ]
        return "\n".join(lines)

    @staticmethod
    def to_json(report: dict[str, Any]) -> str:
        return json.dumps(report, indent=2)
