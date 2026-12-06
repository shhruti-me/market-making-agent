from decimal import Decimal
import random

from market_maker.domain import BookLevel, EventType, MarketEvent, Side, TradePrint


class ScenarioGenerator:
    def __init__(self, seed: int = 42, symbol: str = "SAMPLE", tick_size: Decimal = Decimal("0.01")) -> None:
        self._rng = random.Random(seed)
        self._symbol = symbol
        self._tick = tick_size

    def _round_tick(self, value: float) -> Decimal:
        ticks = max(1, round(value / float(self._tick)))
        return Decimal(ticks) * self._tick

    def generate_mixed(
        self,
        n_events: int = 300,
        start_price: float = 100.0,
        step_ms: int = 100,
    ) -> list[MarketEvent]:
        events: list[MarketEvent] = []
        mid = start_price
        ts_ns = 1_730_000_000_000_000_000
        step_ns = step_ms * 1_000_000

        for i in range(1, n_events + 1):
            phase = i / max(1, n_events)
            if 0.35 <= phase < 0.55:
                sigma = 0.08
                drift = 0.03
                half_spread = 0.04
                imbalance_bias = 3.0
            elif 0.55 <= phase < 0.75:
                sigma = 0.06
                drift = -0.04
                half_spread = 0.05
                imbalance_bias = 0.35
            else:
                sigma = 0.02
                drift = 0.0
                half_spread = 0.03
                imbalance_bias = 1.0

            mid = max(1.0, mid + drift + self._rng.gauss(0.0, sigma))
            bid_p = self._round_tick(mid - half_spread)
            ask_p = max(bid_p + self._tick, self._round_tick(mid + half_spread))

            base_bid_sz = self._rng.randint(40, 120)
            base_ask_sz = self._rng.randint(40, 120)
            bid_sz = Decimal(max(10, int(base_bid_sz * imbalance_bias)))
            ask_sz = Decimal(max(10, int(base_ask_sz / max(0.25, imbalance_bias))))

            events.append(
                MarketEvent(
                    event_id=f"ev-{i:06d}",
                    symbol=self._symbol,
                    event_type=EventType.BOOK_SNAPSHOT,
                    timestamp_ns=ts_ns,
                    sequence=i * 2 - 1,
                    bids=[
                        BookLevel(price=bid_p, size=bid_sz),
                        BookLevel(price=max(self._tick, bid_p - self._tick * 2), size=Decimal("100")),
                    ],
                    asks=[
                        BookLevel(price=ask_p, size=ask_sz),
                        BookLevel(price=ask_p + self._tick * 2, size=Decimal("100")),
                    ],
                )
            )

            trade_side = Side.BUY if (drift > 0 or (drift == 0 and self._rng.random() < 0.5)) else Side.SELL
            trade_price = ask_p if trade_side == Side.BUY else bid_p
            trade_size = Decimal(self._rng.randint(2, 12))
            events.append(
                MarketEvent(
                    event_id=f"tr-{i:06d}",
                    symbol=self._symbol,
                    event_type=EventType.TRADE,
                    timestamp_ns=ts_ns + step_ns // 2,
                    sequence=i * 2,
                    trade=TradePrint(
                        price=trade_price,
                        size=trade_size,
                        side=trade_side,
                        timestamp_ns=ts_ns + step_ns // 2,
                    ),
                )
            )
            ts_ns += step_ns

        return events

    def generate_toxic_burst(
        self,
        n_steps: int = 80,
        start_price: float = 100.0,
        direction: Side = Side.BUY,
    ) -> list[MarketEvent]:
        events: list[MarketEvent] = []
        mid = start_price
        ts_ns = 1_730_000_000_000_000_000
        step = 0.05 if direction == Side.BUY else -0.05

        for i in range(1, n_steps + 1):
            mid = max(1.0, mid + step + self._rng.gauss(0.0, 0.04))
            bid_p = self._round_tick(mid - 0.03)
            ask_p = max(bid_p + self._tick, self._round_tick(mid + 0.03))
            bid_sz = Decimal("250") if direction == Side.BUY else Decimal("20")
            ask_sz = Decimal("20") if direction == Side.BUY else Decimal("250")

            events.append(
                MarketEvent(
                    event_id=f"tox-b-{i:05d}",
                    symbol=self._symbol,
                    event_type=EventType.BOOK_SNAPSHOT,
                    timestamp_ns=ts_ns,
                    sequence=i * 2 - 1,
                    bids=[BookLevel(price=bid_p, size=bid_sz)],
                    asks=[BookLevel(price=ask_p, size=ask_sz)],
                )
            )
            events.append(
                MarketEvent(
                    event_id=f"tox-t-{i:05d}",
                    symbol=self._symbol,
                    event_type=EventType.TRADE,
                    timestamp_ns=ts_ns + 25_000_000,
                    sequence=i * 2,
                    trade=TradePrint(
                        price=ask_p if direction == Side.BUY else bid_p,
                        size=Decimal("10"),
                        side=direction,
                        timestamp_ns=ts_ns + 25_000_000,
                    ),
                )
            )
            ts_ns += 50_000_000

        return events
