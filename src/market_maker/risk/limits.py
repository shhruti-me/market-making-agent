from decimal import Decimal


class InventoryLimit:
    def __init__(self, max_abs_inventory: Decimal) -> None:
        self._max_abs = max_abs_inventory

    def check_buy(
        self, current_inventory: Decimal, open_buy_size: Decimal, proposed_size: Decimal
    ) -> bool:
        projected = current_inventory + open_buy_size + proposed_size
        return abs(projected) <= self._max_abs

    def check_sell(
        self, current_inventory: Decimal, open_sell_size: Decimal, proposed_size: Decimal
    ) -> bool:
        projected = current_inventory - open_sell_size - proposed_size
        return abs(projected) <= self._max_abs


class OrderSizeLimit:
    def __init__(self, max_order_size: Decimal) -> None:
        self._max_order_size = max_order_size

    def check(self, size: Decimal) -> bool:
        return Decimal("0") < size <= self._max_order_size


class NotionalLimit:
    def __init__(self, max_notional_exposure: Decimal) -> None:
        self._max_notional = max_notional_exposure

    def check(self, projected_inventory: Decimal, reference_price: Decimal | None) -> bool:
        if reference_price is None or reference_price <= 0:
            return False
        return abs(projected_inventory) * reference_price <= self._max_notional


class LossLimit:
    def __init__(self, max_daily_loss: Decimal) -> None:
        self._max_daily_loss = max_daily_loss

    def is_breached(self, total_pnl: Decimal | None) -> bool:
        if total_pnl is None:
            return True
        return total_pnl <= -self._max_daily_loss
