from decimal import Decimal

from market_maker.domain import MarketSnapshot


class FairValueModel:
    def __init__(self, microprice_weight: float = 0.5) -> None:
        if not 0.0 <= microprice_weight <= 1.0:
            raise ValueError("microprice_weight must be in [0.0, 1.0]")
        self._weight = Decimal(str(microprice_weight))

    def estimate(self, snapshot: MarketSnapshot) -> Decimal | None:
        best_bid = snapshot.best_bid
        best_ask = snapshot.best_ask
        if best_bid is None or best_ask is None:
            return None

        mid = (best_bid.price + best_ask.price) / Decimal("2")
        total_size = best_bid.size + best_ask.size
        if total_size <= 0 or best_bid.size <= 0 or best_ask.size <= 0:
            return mid

        microprice = (
            best_ask.price * best_bid.size + best_bid.price * best_ask.size
        ) / total_size
        return (Decimal("1") - self._weight) * mid + self._weight * microprice
