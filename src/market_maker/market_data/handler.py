from dataclasses import dataclass

from market_maker.config import MarketDataConfig
from market_maker.domain import EventType, MarketEvent, MarketSnapshot
from market_maker.market_data.order_book import OrderBook
from market_maker.market_data.validation import (
    MarketDataValidationError,
    StalenessGuard,
    validate_market_event,
)


@dataclass(frozen=True)
class MarketDataResult:
    accepted: bool
    snapshot: MarketSnapshot | None
    reason: str | None = None
    sequence_gap: bool = False


class MarketDataHandler:
    def __init__(self, symbol: str, config: MarketDataConfig) -> None:
        self.symbol = symbol
        self._config = config
        self._book = OrderBook(symbol)
        self._staleness_guard = StalenessGuard(config.max_staleness_ms)
        self._last_sequence: int | None = None
        self._last_timestamp_ns: int | None = None

    @property
    def book(self) -> OrderBook:
        return self._book

    def is_stale(self, current_timestamp_ns: int) -> bool:
        if self._last_timestamp_ns is None:
            return True
        return self._staleness_guard.is_stale(self._last_timestamp_ns, current_timestamp_ns)

    def on_event(
        self,
        event: MarketEvent,
        current_timestamp_ns: int | None = None,
    ) -> MarketDataResult:
        try:
            validate_market_event(event, self.symbol)
        except MarketDataValidationError as exc:
            return MarketDataResult(accepted=False, snapshot=None, reason=str(exc))

        if current_timestamp_ns is not None and self._staleness_guard.is_stale(
            event.timestamp_ns, current_timestamp_ns
        ):
            return MarketDataResult(accepted=False, snapshot=None, reason="STALE_EVENT")

        if self._last_timestamp_ns is not None and event.timestamp_ns < self._last_timestamp_ns:
            return MarketDataResult(
                accepted=False, snapshot=None, reason="OUT_OF_ORDER_TIMESTAMP"
            )

        sequence_gap = False
        if self._last_sequence is not None:
            if self._config.require_monotonic_sequence and event.sequence <= self._last_sequence:
                reason = (
                    "DUPLICATE_SEQUENCE"
                    if event.sequence == self._last_sequence
                    else "OUT_OF_ORDER_SEQUENCE"
                )
                return MarketDataResult(accepted=False, snapshot=None, reason=reason)
            if event.sequence > self._last_sequence + 1:
                sequence_gap = True

        if event.event_type == EventType.BOOK_SNAPSHOT:
            self._book.apply_snapshot(
                event.bids, event.asks, event.sequence, event.timestamp_ns
            )
        elif event.event_type == EventType.BOOK_DELTA:
            applied = self._book.apply_delta(
                event.bids, event.asks, event.sequence, event.timestamp_ns
            )
            if not applied:
                return MarketDataResult(
                    accepted=False, snapshot=None, reason="CROSSED_OR_LOCKED_BOOK"
                )
        elif event.event_type == EventType.TRADE and event.trade is not None:
            self._book.record_trade(event.trade, event.sequence, event.timestamp_ns)

        self._last_sequence = event.sequence
        self._last_timestamp_ns = event.timestamp_ns
        return MarketDataResult(
            accepted=True,
            snapshot=self._book.snapshot(),
            reason=None,
            sequence_gap=sequence_gap,
        )
