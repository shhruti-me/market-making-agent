from decimal import Decimal

from market_maker.domain import Fill, MarketSnapshot, Order, OrderStatus, Side
from market_maker.execution.interface import CancelResult, ExecutionClient, OrderAck


class SimulatedExchange(ExecutionClient):
    def __init__(self, fee_per_unit: Decimal = Decimal("0")) -> None:
        self._fee_per_unit = fee_per_unit
        self._exch_seq = 0
        self._fill_seq = 0
        self._orders: dict[str, Order] = {}

    def submit_order(self, order: Order) -> OrderAck:
        if order.size <= 0 or order.price <= 0:
            return OrderAck(
                client_order_id=order.client_order_id,
                accepted=False,
                reason="INVALID_ORDER",
            )
        if order.client_order_id in self._orders:
            return OrderAck(
                client_order_id=order.client_order_id,
                accepted=False,
                reason="DUPLICATE_CLIENT_ORDER_ID",
            )
        self._exch_seq += 1
        exch_id = f"exch-{self._exch_seq:06d}"
        stored = order.model_copy(
            update={"exchange_order_id": exch_id, "status": OrderStatus.OPEN}
        )
        self._orders[order.client_order_id] = stored
        return OrderAck(
            client_order_id=order.client_order_id,
            accepted=True,
            exchange_order_id=exch_id,
        )

    def cancel_order(self, client_order_id: str) -> CancelResult:
        order = self._orders.get(client_order_id)
        if order is None:
            return CancelResult(
                client_order_id=client_order_id,
                cancelled=False,
                status=OrderStatus.REJECTED,
                reason="UNKNOWN_ORDER",
            )
        if order.status in (OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED):
            return CancelResult(
                client_order_id=client_order_id,
                cancelled=False,
                status=order.status,
                reason="ALREADY_TERMINAL",
            )
        order.status = OrderStatus.CANCELLED
        return CancelResult(
            client_order_id=client_order_id,
            cancelled=True,
            status=OrderStatus.CANCELLED,
        )

    def get_order_status(self, client_order_id: str) -> OrderStatus | None:
        order = self._orders.get(client_order_id)
        return order.status if order is not None else None

    def reconcile_open_orders(self) -> list[Order]:
        return [
            o.model_copy()
            for o in self._orders.values()
            if o.status in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED)
        ]

    def match_snapshot(self, snapshot: MarketSnapshot) -> list[Fill]:
        fills: list[Fill] = []
        best_bid = snapshot.best_bid
        best_ask = snapshot.best_ask

        for order in self._orders.values():
            if order.status not in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED):
                continue
            remaining = order.remaining_size
            if remaining <= 0:
                continue

            fill_price: Decimal | None = None
            avail_size = Decimal("0")

            if order.side == Side.BUY and best_ask is not None and order.price >= best_ask.price:
                fill_price = order.price if order.price < best_ask.price else best_ask.price
                avail_size = best_ask.size
            elif order.side == Side.SELL and best_bid is not None and order.price <= best_bid.price:
                fill_price = order.price if order.price > best_bid.price else best_bid.price
                avail_size = best_bid.size
            elif snapshot.last_trade is not None:
                trade = snapshot.last_trade
                if order.side == Side.BUY and trade.side == Side.SELL and trade.price <= order.price:
                    fill_price = order.price
                    avail_size = trade.size
                elif order.side == Side.SELL and trade.side == Side.BUY and trade.price >= order.price:
                    fill_price = order.price
                    avail_size = trade.size

            if fill_price is None or avail_size <= 0:
                continue

            fill_qty = min(remaining, avail_size)
            self._fill_seq += 1
            fee = self._fee_per_unit * fill_qty
            fill = Fill(
                fill_id=f"fill-{self._fill_seq:06d}",
                client_order_id=order.client_order_id,
                symbol=order.symbol,
                side=order.side,
                price=fill_price,
                size=fill_qty,
                fee=fee,
                timestamp_ns=snapshot.timestamp_ns,
            )
            order.filled_size += fill_qty
            order.status = (
                OrderStatus.FILLED
                if order.filled_size >= order.size
                else OrderStatus.PARTIALLY_FILLED
            )
            order.updated_ns = snapshot.timestamp_ns
            fills.append(fill)

        return fills
