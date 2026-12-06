from collections import deque
from dataclasses import dataclass
from decimal import Decimal

from market_maker.domain import MarketSnapshot, Side


@dataclass(frozen=True)
class PendingMarkout:
    fill_id: str
    side: Side
    fill_price: Decimal
    timestamp_ns: int


@dataclass(frozen=True)
class SignalBundle:
    fair_value: Decimal | None
    volatility: float
    book_imbalance: float
    trade_imbalance: float
    toxicity_score: float
    is_toxic_paused: bool


class ToxicityModel:
    def __init__(
        self,
        pause_threshold: float = 0.85,
        resume_threshold: float = 0.65,
        cooldown_ms: int = 500,
        markout_horizon_ms: int = 1000,
        vol_scale: float = 0.005,
    ) -> None:
        self._pause_threshold = pause_threshold
        self._resume_threshold = resume_threshold
        self._cooldown_ns = cooldown_ms * 1_000_000
        self._markout_horizon_ns = markout_horizon_ms * 1_000_000
        self._vol_scale = max(vol_scale, 1e-8)
        self._pending_markouts: deque[PendingMarkout] = deque()
        self._adverse_markout_ewma: float = 0.0
        self._paused: bool = False
        self._paused_since_ns: int = 0
        self._last_score: float = 0.0

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def adverse_markout_ewma(self) -> float:
        return self._adverse_markout_ewma

    def record_fill(
        self, fill_id: str, side: Side, fill_price: Decimal, timestamp_ns: int
    ) -> None:
        self._pending_markouts.append(
            PendingMarkout(
                fill_id=fill_id,
                side=side,
                fill_price=fill_price,
                timestamp_ns=timestamp_ns,
            )
        )

    def update_markouts(self, mid_price: Decimal | None, now_ns: int) -> None:
        if mid_price is None or mid_price <= 0:
            return
        while (
            self._pending_markouts
            and (now_ns - self._pending_markouts[0].timestamp_ns) >= self._markout_horizon_ns
        ):
            item = self._pending_markouts.popleft()
            if item.fill_price <= 0:
                continue
            if item.side == Side.BUY:
                adverse = float((item.fill_price - mid_price) / item.fill_price)
            else:
                adverse = float((mid_price - item.fill_price) / item.fill_price)
            adverse_clipped = max(0.0, adverse)
            self._adverse_markout_ewma = (
                0.7 * self._adverse_markout_ewma + 0.3 * adverse_clipped
            )

    def evaluate(
        self,
        snapshot: MarketSnapshot,
        volatility: float,
        book_imbalance: float,
        trade_imbalance: float,
        trade_intensity: float,
        now_ns: int,
    ) -> float:
        self.update_markouts(snapshot.mid_price, now_ns)

        vol_component = min(1.0, volatility / self._vol_scale)
        book_imb_component = min(1.0, abs(book_imbalance))
        flow_component = min(1.0, abs(trade_imbalance) * min(1.0, trade_intensity / 5.0))
        markout_component = min(1.0, self._adverse_markout_ewma / 0.005)

        raw = (
            0.35 * vol_component
            + 0.25 * book_imb_component
            + 0.20 * flow_component
            + 0.20 * markout_component
        )
        score = max(0.0, min(1.0, raw))
        self._last_score = score

        if not self._paused and score >= self._pause_threshold:
            self._paused = True
            self._paused_since_ns = now_ns
        elif self._paused:
            cooldown_elapsed = (now_ns - self._paused_since_ns) >= self._cooldown_ns
            if cooldown_elapsed and score <= self._resume_threshold:
                self._paused = False

        return score
