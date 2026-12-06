from abc import ABC, abstractmethod
from dataclasses import dataclass

from market_maker.domain import Order, OrderStatus


@dataclass(frozen=True)
class OrderAck:
    client_order_id: str
    accepted: bool
    exchange_order_id: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class CancelResult:
    client_order_id: str
    cancelled: bool
    status: OrderStatus
    reason: str | None = None


class ExecutionClient(ABC):
    @abstractmethod
    def submit_order(self, order: Order) -> OrderAck:
        ...

    @abstractmethod
    def cancel_order(self, client_order_id: str) -> CancelResult:
        ...

    @abstractmethod
    def get_order_status(self, client_order_id: str) -> OrderStatus | None:
        ...

    @abstractmethod
    def reconcile_open_orders(self) -> list[Order]:
        ...
