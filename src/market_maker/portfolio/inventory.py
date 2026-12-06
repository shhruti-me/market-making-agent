from decimal import Decimal

from market_maker.domain import Fill, Position, Side


class PositionBook:
    def __init__(self, symbol: str) -> None:
        self._symbol = symbol
        self._position = Position(symbol=symbol)
        self._avg_entry_price = Decimal("0")
        self._seen_fill_ids: set[str] = set()

    @property
    def position(self) -> Position:
        return self._position

    @property
    def quantity(self) -> Decimal:
        return self._position.quantity

    @property
    def avg_entry_price(self) -> Decimal:
        return self._avg_entry_price

    def has_fill(self, fill_id: str) -> bool:
        return fill_id in self._seen_fill_ids

    def apply_fill(self, fill: Fill) -> bool:
        if fill.symbol != self._symbol:
            raise ValueError(f"Fill symbol {fill.symbol} does not match {self._symbol}")
        if fill.fill_id in self._seen_fill_ids:
            return False

        self._seen_fill_ids.add(fill.fill_id)
        signed_qty = fill.size if fill.side == Side.BUY else -fill.size
        old_qty = self._position.quantity
        new_qty = old_qty + signed_qty

        if fill.side == Side.BUY:
            self._position.cash -= fill.price * fill.size
        else:
            self._position.cash += fill.price * fill.size

        self._position.total_fees += fill.fee

        if old_qty == 0 or (old_qty > 0 and signed_qty > 0) or (old_qty < 0 and signed_qty < 0):
            total_abs = abs(old_qty) + fill.size
            self._avg_entry_price = (
                (abs(old_qty) * self._avg_entry_price + fill.size * fill.price) / total_abs
            )
        else:
            closed_qty = min(abs(old_qty), fill.size)
            if old_qty > 0:
                self._position.realized_pnl += (fill.price - self._avg_entry_price) * closed_qty
            else:
                self._position.realized_pnl += (self._avg_entry_price - fill.price) * closed_qty

            if new_qty == 0:
                self._avg_entry_price = Decimal("0")
            elif (old_qty > 0 > new_qty) or (old_qty < 0 < new_qty):
                self._avg_entry_price = fill.price

        self._position.quantity = new_qty
        return True
