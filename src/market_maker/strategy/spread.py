from decimal import Decimal


class SpreadModel:
    def __init__(
        self,
        tick_size: Decimal,
        base_half_spread_ticks: int = 2,
        volatility_spread_multiplier: float = 1.0,
        toxicity_spread_multiplier: float = 1.5,
        fee_per_unit: Decimal = Decimal("0"),
    ) -> None:
        self._tick_size = tick_size
        self._base_half_spread = tick_size * Decimal(base_half_spread_ticks)
        self._vol_mult = volatility_spread_multiplier
        self._tox_mult = toxicity_spread_multiplier
        self._fee_per_unit = fee_per_unit

    def compute_half_spread(
        self,
        fair_value: Decimal,
        volatility: float,
        toxicity_score: float,
    ) -> Decimal:
        vol_component = fair_value * Decimal(str(volatility * self._vol_mult))
        tox_factor = Decimal(str(1.0 + self._tox_mult * max(0.0, min(1.0, toxicity_score))))
        raw = (self._base_half_spread + self._fee_per_unit + vol_component) * tox_factor
        return max(self._tick_size, raw)
