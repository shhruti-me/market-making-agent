from collections import deque

from market_maker.domain import MarketSnapshot, Side, TradePrint


class ImbalanceEstimator:
    def __init__(self, window_ms: int = 5000) -> None:
        self._window_ns = window_ms * 1_000_000
        self._trades: deque[tuple[int, float]] = deque()

    def book_imbalance(self, snapshot: MarketSnapshot, levels: int = 3) -> float:
        bid_vol = sum(float(lvl.size) for lvl in snapshot.bids[:levels])
        ask_vol = sum(float(lvl.size) for lvl in snapshot.asks[:levels])
        total = bid_vol + ask_vol
        if total <= 0.0:
            return 0.0
        return (bid_vol - ask_vol) / total

    def record_trade(self, trade: TradePrint, timestamp_ns: int) -> None:
        signed_size = float(trade.size) if trade.side == Side.BUY else -float(trade.size)
        self._trades.append((timestamp_ns, signed_size))
        self._prune(timestamp_ns)

    def trade_imbalance(self, now_ns: int) -> tuple[float, float]:
        self._prune(now_ns)
        if not self._trades:
            return 0.0, 0.0
        signed_sum = sum(s for _, s in self._trades)
        abs_sum = sum(abs(s) for _, s in self._trades)
        imbalance = signed_sum / abs_sum if abs_sum > 0.0 else 0.0
        window_sec = max(self._window_ns / 1_000_000_000.0, 1e-6)
        intensity = len(self._trades) / window_sec
        return imbalance, intensity

    def _prune(self, now_ns: int) -> None:
        cutoff = now_ns - self._window_ns
        while self._trades and self._trades[0][0] < cutoff:
            self._trades.popleft()
