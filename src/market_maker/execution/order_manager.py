from decimal import Decimal

from market_maker.domain import Fill, Order, OrderStatus, OrderType, Side


_TERMINAL_STATUSES = {
    OrderStatus.FILLED,
    OrderStatus.CANCELLED,
    OrderStatus.REJECTED,
}
_ACTIVE_STATUSES = {
    OrderStatus.NEW,
    OrderStatus.OPEN,
    OrderStatus.PARTIALLY_FILLED,
    OrderStatus.UNCERTAIN,
}


class OrderManager:
    def __init__(self, prefix: str = "mm") -> None:
        self._prefix = prefix
        self._seq = 0
        self._orders: dict[str, Order] = {}
        self._seen_fill_ids: set[str] = set()

    def next_client_order_id(self) -> str:
        self._seq += 1
        return f"{self._prefix}-{self._seq:06d}"

    def create_order(
        self,
        symbol: str,
        side: Side,
        price: Decimal,
        size: Decimal,
        timestamp_ns: int,
        order_type: OrderType = OrderType.LIMIT,
    ) -> Order:
        cid = self.next_client_order_id()
        order = Order(
            client_order_id=cid,
            symbol=symbol,
            side=side,
            price=price,
            size=size,
            order_type=order_type,
            status=OrderStatus.NEW,
            created_ns=timestamp_ns,
            updated_ns=timestamp_ns,
        )
        self._orders[cid] = order
        return order

    def get(self, client_order_id: str) -> Order | None:
        return self._orders.get(client_order_id)

    def open_orders(self) -> list[Order]:
        return [o for o in self._orders.values() if o.status in _ACTIVE_STATUSES]

    def open_size_by_side(self, side: Side) -> Decimal:
        return sum(
            (o.remaining_size for o in self._orders.values() if o.side == side and o.status in _ACTIVE_STATUSES),
            Decimal("0"),
        )

    def open_count_by_side(self, side: Side) -> int:
        return sum(
            1 for o in self._orders.values() if o.side == side and o.status in _ACTIVE_STATUSES
        )

    def on_ack(
        self,
        client_order_id: str,
        exchange_order_id: str,
        timestamp_ns: int,
    ) -> Order:
        order = self._orders[client_order_id]
        order.exchange_order_id = exchange_order_id
        if order.status == OrderStatus.NEW:
            order.status = OrderStatus.OPEN
        order.updated_ns = timestamp_ns
        return order

    def on_reject(self, client_order_id: str, timestamp_ns: int) -> Order:
        order = self._orders[client_order_id]
        if order.status not in _TERMINAL_STATUSES:
            order.status = OrderStatus.REJECTED
            order.updated_ns = timestamp_ns
        return order

    def on_cancel(self, client_order_id: str, timestamp_ns: int) -> Order:
        order = self._orders[client_order_id]
        if order.status not in _TERMINAL_STATUSES:
            order.status = OrderStatus.CANCELLED
            order.updated_ns = timestamp_ns
        return order

    def mark_uncertain(self, client_order_id: str, timestamp_ns: int) -> Order:
        order = self._orders[client_order_id]
        if order.status not in _TERMINAL_STATUSES:
            order.status = OrderStatus.UNCERTAIN
            order.updated_ns = timestamp_ns
        return order

    def reconcile_status(
        self, client_order_id: str, status: OrderStatus, timestamp_ns: int
    ) -> Order:
        order = self._orders[client_order_id]
        order.status = status
        order.updated_ns = timestamp_ns
        return order

    def on_fill(self, fill: Fill) -> bool:
        if fill.fill_id in self._seen_fill_ids:
            return False
        order = self._orders.get(fill.client_order_id)
        if order is None:
            return False
        self._seen_fill_ids.add(fill.fill_id)
        new_filled = min(order.size, order.filled_size + fill.size)
        order.filled_size = new_filled
        if new_filled >= order.size:
            order.status = OrderStatus.FILLED
        elif order.status != OrderStatus.CANCELLED:
            order.status = OrderStatus.PARTIALLY_FILLED
        order.updated_ns = fill.timestamp_ns
        return True
