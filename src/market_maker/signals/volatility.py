import math
from decimal import Decimal


class VolatilityEstimator:
    def __init__(self, decay: float = 0.94) -> None:
        if not 0.0 < decay < 1.0:
            raise ValueError("decay must be in (0.0, 1.0)")
        self._decay = decay
        self._last_price: float | None = None
        self._variance: float = 0.0
        self._samples: int = 0

    @property
    def current(self) -> float:
        return math.sqrt(self._variance) if self._samples >= 2 else 0.0

    def update(self, price: Decimal | None) -> float:
        if price is None or price <= 0:
            return self.current
        p = float(price)
        if self._last_price is not None and self._last_price > 0.0:
            ret = math.log(p / self._last_price)
            if self._samples == 1:
                self._variance = ret * ret
            else:
                self._variance = self._decay * self._variance + (1.0 - self._decay) * (ret * ret)
        self._last_price = p
        self._samples += 1
        return self.current
