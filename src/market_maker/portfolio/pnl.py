from dataclasses import dataclass
from decimal import Decimal

from market_maker.portfolio.inventory import PositionBook


@dataclass(frozen=True)
class PnLSnapshot:
    symbol: str
    quantity: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    total_fees: Decimal
    net_pnl: Decimal


class PnLCalculator:
    def compute(self, book: PositionBook, mark_price: Decimal | None) -> PnLSnapshot:
        pos = book.position
        unrealized = Decimal("0")
        if pos.quantity != 0 and mark_price is not None and mark_price > 0:
            if pos.quantity > 0:
                unrealized = (mark_price - book.avg_entry_price) * pos.quantity
            else:
                unrealized = (book.avg_entry_price - mark_price) * abs(pos.quantity)

        net = pos.realized_pnl + unrealized - pos.total_fees
        return PnLSnapshot(
            symbol=pos.symbol,
            quantity=pos.quantity,
            realized_pnl=pos.realized_pnl,
            unrealized_pnl=unrealized,
            total_fees=pos.total_fees,
            net_pnl=net,
        )
