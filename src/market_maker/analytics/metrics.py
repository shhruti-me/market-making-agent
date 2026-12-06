from dataclasses import dataclass
from decimal import Decimal
import math
import numpy as np

from market_maker.domain import Fill, Side
from market_maker.portfolio import PnLSnapshot


@dataclass(frozen=True)
class RunMetrics:
    events_processed: int
    accepted_events: int
    rejected_events: int
    quotes_submitted: int
    fills_count: int
    total_volume: float
    net_pnl: float
    realized_pnl: float
    unrealized_pnl: float
    total_fees: float
    max_drawdown: float
    spread_capture_avg: float
    fill_rate: float
    quote_to_fill_ratio: float
    max_abs_inventory: float
    inventory_utilization: float
    limit_breaches: int
    markout_1s_bps: float
    latency_p50_us: float
    latency_p95_us: float
    latency_p99_us: float
    events_per_sec: float
    sharpe_like: float


class MetricsCollector:
    def __init__(self, max_abs_inventory: Decimal, markout_horizon_ns: int = 1_000_000_000) -> None:
        self._max_abs_inventory = float(max_abs_inventory)
        self._markout_horizon_ns = markout_horizon_ns
        self._events_processed = 0
        self._accepted_events = 0
        self._rejected_events = 0
        self._quotes_submitted = 0
        self._fills_count = 0
        self._total_volume = 0.0
        self._spread_captures: list[float] = []
        self._latencies_ns: list[int] = []
        self._equity_curve: list[float] = []
        self._max_abs_inv_seen = 0.0
        self._limit_breaches = 0
        self._pending_markouts: list[tuple[int, Side, float]] = []
        self._markout_bps: list[float] = []
        self._last_pnl: PnLSnapshot | None = None

    def record_event(self, accepted: bool) -> None:
        self._events_processed += 1
        if accepted:
            self._accepted_events += 1
        else:
            self._rejected_events += 1

    def record_quote(self, has_bid_or_ask: bool, latency_ns: int) -> None:
        if has_bid_or_ask:
            self._quotes_submitted += 1
        self._latencies_ns.append(latency_ns)

    def record_fill(self, fill: Fill, mid_price: Decimal | None) -> None:
        self._fills_count += 1
        self._total_volume += float(fill.size)
        if mid_price is not None and mid_price > 0:
            capture = (
                float(mid_price - fill.price)
                if fill.side == Side.BUY
                else float(fill.price - mid_price)
            )
            self._spread_captures.append(capture)
        self._pending_markouts.append((fill.timestamp_ns, fill.side, float(fill.price)))

    def record_state(
        self,
        pnl: PnLSnapshot,
        mid_price: Decimal | None,
        timestamp_ns: int,
    ) -> None:
        self._last_pnl = pnl
        net = float(pnl.net_pnl)
        self._equity_curve.append(net)
        abs_inv = abs(float(pnl.quantity))
        if abs_inv > self._max_abs_inv_seen:
            self._max_abs_inv_seen = abs_inv
        if abs_inv > self._max_abs_inventory:
            self._limit_breaches += 1

        if mid_price is not None and mid_price > 0 and self._pending_markouts:
            mid_f = float(mid_price)
            still_pending: list[tuple[int, Side, float]] = []
            for ts, side, f_price in self._pending_markouts:
                if (timestamp_ns - ts) >= self._markout_horizon_ns and f_price > 0:
                    bps = (
                        ((mid_f - f_price) / f_price) * 10000.0
                        if side == Side.BUY
                        else ((f_price - mid_f) / f_price) * 10000.0
                    )
                    self._markout_bps.append(bps)
                else:
                    still_pending.append((ts, side, f_price))
            self._pending_markouts = still_pending

    def finalize(self, elapsed_seconds: float) -> RunMetrics:
        pnl = self._last_pnl
        net_pnl = float(pnl.net_pnl) if pnl else 0.0
        realized = float(pnl.realized_pnl) if pnl else 0.0
        unrealized = float(pnl.unrealized_pnl) if pnl else 0.0
        fees = float(pnl.total_fees) if pnl else 0.0

        max_dd = 0.0
        peak = float("-inf")
        for eq in self._equity_curve:
            if eq > peak:
                peak = eq
            dd = peak - eq
            if dd > max_dd:
                max_dd = dd

        sharpe = 0.0
        if len(self._equity_curve) >= 3:
            diffs = np.diff(np.array(self._equity_curve, dtype=float))
            std = float(np.std(diffs))
            if std > 1e-12:
                sharpe = float(np.mean(diffs)) / std * math.sqrt(len(diffs))

        if self._latencies_ns:
            lat_us = np.array(self._latencies_ns, dtype=float) / 1000.0
            p50 = float(np.percentile(lat_us, 50))
            p95 = float(np.percentile(lat_us, 95))
            p99 = float(np.percentile(lat_us, 99))
        else:
            p50 = p95 = p99 = 0.0

        fill_rate = (
            self._fills_count / self._quotes_submitted if self._quotes_submitted > 0 else 0.0
        )
        quote_to_fill = (
            self._quotes_submitted / self._fills_count if self._fills_count > 0 else 0.0
        )
        spread_capture = (
            float(np.mean(self._spread_captures)) if self._spread_captures else 0.0
        )
        markout_bps = float(np.mean(self._markout_bps)) if self._markout_bps else 0.0
        inv_util = (
            self._max_abs_inv_seen / self._max_abs_inventory
            if self._max_abs_inventory > 0
            else 0.0
        )
        eps = self._events_processed / elapsed_seconds if elapsed_seconds > 0 else 0.0

        return RunMetrics(
            events_processed=self._events_processed,
            accepted_events=self._accepted_events,
            rejected_events=self._rejected_events,
            quotes_submitted=self._quotes_submitted,
            fills_count=self._fills_count,
            total_volume=round(self._total_volume, 4),
            net_pnl=round(net_pnl, 6),
            realized_pnl=round(realized, 6),
            unrealized_pnl=round(unrealized, 6),
            total_fees=round(fees, 6),
            max_drawdown=round(max_dd, 6),
            spread_capture_avg=round(spread_capture, 6),
            fill_rate=round(fill_rate, 6),
            quote_to_fill_ratio=round(quote_to_fill, 4),
            max_abs_inventory=round(self._max_abs_inv_seen, 4),
            inventory_utilization=round(inv_util, 4),
            limit_breaches=self._limit_breaches,
            markout_1s_bps=round(markout_bps, 4),
            latency_p50_us=round(p50, 2),
            latency_p95_us=round(p95, 2),
            latency_p99_us=round(p99, 2),
            events_per_sec=round(eps, 2),
            sharpe_like=round(sharpe, 4),
        )
