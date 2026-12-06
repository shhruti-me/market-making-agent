from decimal import Decimal, ROUND_DOWN


class QuoteSizer:
    def __init__(
        self,
        max_quote_size: Decimal,
        max_abs_inventory: Decimal,
        lot_size: Decimal,
    ) -> None:
        self._max_quote_size = max_quote_size
        self._max_abs_inventory = max_abs_inventory
        self._lot_size = lot_size

    def _round_lot(self, raw_size: Decimal) -> Decimal:
        if raw_size < self._lot_size:
            return Decimal("0")
        lots = (raw_size / self._lot_size).to_integral_value(rounding=ROUND_DOWN)
        return min(self._max_quote_size, lots * self._lot_size)

    def compute_sizes(
        self,
        inventory: Decimal,
        toxicity_score: float,
    ) -> tuple[Decimal, Decimal]:
        tox_scale = Decimal(str(max(0.1, 1.0 - 0.5 * max(0.0, min(1.0, toxicity_score)))))
        base = self._max_quote_size * tox_scale

        inv_ratio = float(inventory / self._max_abs_inventory)
        inv_ratio = max(-1.0, min(1.0, inv_ratio))

        bid_scale = Decimal(str(max(0.0, 1.0 - max(0.0, inv_ratio))))
        ask_scale = Decimal(str(max(0.0, 1.0 - max(0.0, -inv_ratio))))

        bid_size = self._round_lot(base * bid_scale)
        ask_size = self._round_lot(base * ask_scale)
        return bid_size, ask_size
