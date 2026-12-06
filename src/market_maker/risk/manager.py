from dataclasses import dataclass
from decimal import Decimal

from market_maker.config import RiskConfig
from market_maker.domain import Quote, QuoteSide, RiskStatus
from market_maker.risk.kill_switch import KillSwitch
from market_maker.risk.limits import (
    InventoryLimit,
    LossLimit,
    NotionalLimit,
    OrderSizeLimit,
)


@dataclass(frozen=True)
class RiskCheckResult:
    status: RiskStatus
    approved_quote: Quote
    reason_codes: list[str]


class RiskManager:
    def __init__(self, config: RiskConfig) -> None:
        self._config = config
        self._kill_switch = KillSwitch(enabled=config.kill_switch_enabled)
        self._inventory_limit = InventoryLimit(config.max_abs_inventory)
        self._order_size_limit = OrderSizeLimit(config.max_order_size)
        self._notional_limit = NotionalLimit(config.max_notional_exposure)
        self._loss_limit = LossLimit(config.max_daily_loss)

    @property
    def kill_switch(self) -> KillSwitch:
        return self._kill_switch

    def _empty_quote(self, quote: Quote) -> Quote:
        return Quote(symbol=quote.symbol, timestamp_ns=quote.timestamp_ns, bid=None, ask=None)

    def _check_side(
        self,
        side_name: str,
        quote_side: QuoteSide | None,
        current_inventory: Decimal,
        open_side_size: Decimal,
        open_side_count: int,
        reference_price: Decimal | None,
        is_buy: bool,
        reasons: list[str],
    ) -> QuoteSide | None:
        if quote_side is None:
            return None
        if quote_side.price <= 0 or quote_side.size <= 0:
            reasons.append(f"{side_name}_INVALID_PRICE_OR_SIZE")
            return None
        if not self._order_size_limit.check(quote_side.size):
            reasons.append(f"{side_name}_ORDER_SIZE_LIMIT")
            return None
        if open_side_count >= self._config.max_open_orders_per_side:
            reasons.append(f"{side_name}_MAX_OPEN_ORDERS")
            return None

        if is_buy:
            inv_ok = self._inventory_limit.check_buy(
                current_inventory, open_side_size, quote_side.size
            )
            projected = current_inventory + open_side_size + quote_side.size
        else:
            inv_ok = self._inventory_limit.check_sell(
                current_inventory, open_side_size, quote_side.size
            )
            projected = current_inventory - open_side_size - quote_side.size

        if not inv_ok:
            reasons.append(f"{side_name}_INVENTORY_LIMIT")
            return None
        if not self._notional_limit.check(projected, reference_price):
            reasons.append(f"{side_name}_NOTIONAL_LIMIT")
            return None
        return quote_side

    def evaluate_quote(
        self,
        quote: Quote,
        current_inventory: Decimal,
        total_pnl: Decimal | None,
        reference_price: Decimal | None,
        is_market_stale: bool,
        open_buy_size: Decimal = Decimal("0"),
        open_sell_size: Decimal = Decimal("0"),
        open_buy_count: int = 0,
        open_sell_count: int = 0,
    ) -> RiskCheckResult:
        empty = self._empty_quote(quote)

        if self._kill_switch.is_active:
            return RiskCheckResult(
                status=RiskStatus.HALTED,
                approved_quote=empty,
                reason_codes=["KILL_SWITCH_ACTIVE"],
            )

        if self._loss_limit.is_breached(total_pnl):
            self._kill_switch.trigger("DAILY_LOSS_LIMIT_BREACHED")
            return RiskCheckResult(
                status=RiskStatus.HALTED,
                approved_quote=empty,
                reason_codes=["DAILY_LOSS_LIMIT_BREACHED"],
            )

        if is_market_stale:
            return RiskCheckResult(
                status=RiskStatus.REJECTED,
                approved_quote=empty,
                reason_codes=["STALE_MARKET_DATA"],
            )

        if quote.bid is not None and quote.ask is not None and quote.bid.price >= quote.ask.price:
            return RiskCheckResult(
                status=RiskStatus.REJECTED,
                approved_quote=empty,
                reason_codes=["CROSSED_OR_LOCKED_QUOTE"],
            )

        if quote.bid is None and quote.ask is None:
            return RiskCheckResult(
                status=RiskStatus.APPROVED,
                approved_quote=empty,
                reason_codes=["NO_QUOTES_REQUESTED"],
            )

        reasons: list[str] = []
        approved_bid = self._check_side(
            side_name="BID",
            quote_side=quote.bid,
            current_inventory=current_inventory,
            open_side_size=open_buy_size,
            open_side_count=open_buy_count,
            reference_price=reference_price,
            is_buy=True,
            reasons=reasons,
        )
        approved_ask = self._check_side(
            side_name="ASK",
            quote_side=quote.ask,
            current_inventory=current_inventory,
            open_side_size=open_sell_size,
            open_side_count=open_sell_count,
            reference_price=reference_price,
            is_buy=False,
            reasons=reasons,
        )

        if approved_bid is None and approved_ask is None:
            return RiskCheckResult(
                status=RiskStatus.REJECTED,
                approved_quote=empty,
                reason_codes=reasons,
            )

        if not reasons:
            reasons.append("RISK_APPROVED")

        return RiskCheckResult(
            status=RiskStatus.APPROVED,
            approved_quote=Quote(
                symbol=quote.symbol,
                timestamp_ns=quote.timestamp_ns,
                bid=approved_bid,
                ask=approved_ask,
            ),
            reason_codes=reasons,
        )
