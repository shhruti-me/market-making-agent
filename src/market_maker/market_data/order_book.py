from decimal import Decimal

from market_maker.domain import BookLevel, MarketSnapshot, TradePrint


class OrderBook:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self._bids: dict[Decimal, Decimal] = {}
        self._asks: dict[Decimal, Decimal] = {}
        self._last_trade: TradePrint | None = None
        self._sequence: int = 0
        self._timestamp_ns: int = 0

    def apply_snapshot(
        self,
        bids: list[BookLevel],
        asks: list[BookLevel],
        sequence: int,
        timestamp_ns: int,
    ) -> None:
        self._bids = {lvl.price: lvl.size for lvl in bids if lvl.size > 0}
        self._asks = {lvl.price: lvl.size for lvl in asks if lvl.size > 0}
        self._sequence = sequence
        self._timestamp_ns = timestamp_ns

    def apply_delta(
        self,
        bids: list[BookLevel],
        asks: list[BookLevel],
        sequence: int,
        timestamp_ns: int,
    ) -> bool:
        prev_bids = self._bids.copy()
        prev_asks = self._asks.copy()
        for lvl in bids:
            if lvl.size == 0:
                self._bids.pop(lvl.price, None)
            else:
                self._bids[lvl.price] = lvl.size
        for lvl in asks:
            if lvl.size == 0:
                self._asks.pop(lvl.price, None)
            else:
                self._asks[lvl.price] = lvl.size
        if self.is_crossed_or_locked():
            self._bids = prev_bids
            self._asks = prev_asks
            return False
        self._sequence = sequence
        self._timestamp_ns = timestamp_ns
        return True

    def record_trade(self, trade: TradePrint, sequence: int, timestamp_ns: int) -> None:
        self._last_trade = trade
        self._sequence = sequence
        self._timestamp_ns = timestamp_ns

    def is_crossed_or_locked(self) -> bool:
        if not self._bids or not self._asks:
            return False
        return max(self._bids) >= min(self._asks)

    def snapshot(self, depth: int = 10) -> MarketSnapshot:
        sorted_bids = [
            BookLevel(price=p, size=self._bids[p])
            for p in sorted(self._bids, reverse=True)[:depth]
        ]
        sorted_asks = [
            BookLevel(price=p, size=self._asks[p])
            for p in sorted(self._asks)[:depth]
        ]
        return MarketSnapshot(
            symbol=self.symbol,
            timestamp_ns=self._timestamp_ns,
            sequence=self._sequence,
            bids=sorted_bids,
            asks=sorted_asks,
            last_trade=self._last_trade,
        )
