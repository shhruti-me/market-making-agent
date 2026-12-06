from market_maker.domain import BookLevel, EventType, MarketEvent


class MarketDataValidationError(ValueError):
    pass


class StalenessGuard:
    def __init__(self, max_staleness_ms: int) -> None:
        self._max_staleness_ns = max_staleness_ms * 1_000_000

    def is_stale(self, event_timestamp_ns: int, current_timestamp_ns: int) -> bool:
        if current_timestamp_ns < event_timestamp_ns:
            return False
        return (current_timestamp_ns - event_timestamp_ns) > self._max_staleness_ns


def is_book_crossed_or_locked(bids: list[BookLevel], asks: list[BookLevel]) -> bool:
    if not bids or not asks:
        return False
    best_bid = max(level.price for level in bids)
    best_ask = min(level.price for level in asks)
    return best_bid >= best_ask


def validate_market_event(event: MarketEvent, expected_symbol: str) -> None:
    if event.symbol != expected_symbol:
        raise MarketDataValidationError(
            f"Unexpected symbol {event.symbol}, expected {expected_symbol}"
        )
    if event.event_type == EventType.TRADE and event.trade is None:
        raise MarketDataValidationError("TRADE event must include trade payload")
    if event.event_type == EventType.BOOK_SNAPSHOT:
        if is_book_crossed_or_locked(event.bids, event.asks):
            raise MarketDataValidationError("BOOK_SNAPSHOT is crossed or locked")
