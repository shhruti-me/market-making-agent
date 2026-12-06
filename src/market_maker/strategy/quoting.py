from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from market_maker.config import AgentConfig, RiskConfig, StrategyConfig
from market_maker.domain import Quote, QuoteSide
from market_maker.signals import SignalBundle
from market_maker.strategy.sizing import QuoteSizer
from market_maker.strategy.spread import SpreadModel


@dataclass(frozen=True)
class StrategyOutput:
    quote: Quote
    reservation_price: Decimal | None
    half_spread: Decimal | None
    reason_codes: list[str]


class MarketMakingStrategy:
    def __init__(
        self,
        agent_config: AgentConfig,
        strategy_config: StrategyConfig,
        risk_config: RiskConfig,
        fee_per_unit: Decimal = Decimal("0"),
    ) -> None:
        self._symbol = agent_config.symbol
        self._tick_size = agent_config.tick_size
        self._gamma = strategy_config.inventory_skew_coefficient
        self._horizon = strategy_config.horizon_seconds
        self._spread_model = SpreadModel(
            tick_size=agent_config.tick_size,
            base_half_spread_ticks=strategy_config.base_half_spread_ticks,
            volatility_spread_multiplier=strategy_config.volatility_spread_multiplier,
            toxicity_spread_multiplier=strategy_config.toxicity_spread_multiplier,
            fee_per_unit=fee_per_unit,
        )
        self._sizer = QuoteSizer(
            max_quote_size=strategy_config.max_quote_size,
            max_abs_inventory=risk_config.max_abs_inventory,
            lot_size=agent_config.lot_size,
        )

    def _round_down_tick(self, price: Decimal) -> Decimal:
        ticks = (price / self._tick_size).to_integral_value(rounding=ROUND_FLOOR)
        return max(self._tick_size, ticks * self._tick_size)

    def _round_up_tick(self, price: Decimal) -> Decimal:
        ticks = (price / self._tick_size).to_integral_value(rounding=ROUND_CEILING)
        return max(self._tick_size, ticks * self._tick_size)

    def compute_quote(
        self,
        signals: SignalBundle,
        inventory: Decimal,
        timestamp_ns: int,
    ) -> StrategyOutput:
        if signals.fair_value is None or signals.fair_value <= 0:
            return StrategyOutput(
                quote=Quote(symbol=self._symbol, timestamp_ns=timestamp_ns),
                reservation_price=None,
                half_spread=None,
                reason_codes=["NO_FAIR_VALUE"],
            )

        if signals.is_toxic_paused:
            return StrategyOutput(
                quote=Quote(symbol=self._symbol, timestamp_ns=timestamp_ns),
                reservation_price=signals.fair_value,
                half_spread=None,
                reason_codes=["TOXICITY_PAUSE"],
            )

        fair_value = signals.fair_value
        sigma = max(signals.volatility, float(self._tick_size / fair_value))
        skew = Decimal(
            str(self._gamma * float(inventory) * (sigma ** 2) * self._horizon)
        ) * fair_value
        reservation_price = max(self._tick_size, fair_value - skew)

        half_spread = self._spread_model.compute_half_spread(
            fair_value=fair_value,
            volatility=signals.volatility,
            toxicity_score=signals.toxicity_score,
        )

        bid_price = self._round_down_tick(reservation_price - half_spread)
        ask_price = self._round_up_tick(reservation_price + half_spread)
        if bid_price >= ask_price:
            ask_price = bid_price + self._tick_size

        bid_size, ask_size = self._sizer.compute_sizes(
            inventory=inventory,
            toxicity_score=signals.toxicity_score,
        )

        bid = QuoteSide(price=bid_price, size=bid_size) if bid_size > 0 else None
        ask = QuoteSide(price=ask_price, size=ask_size) if ask_size > 0 else None

        reasons: list[str] = []
        if inventory > 0:
            reasons.append("INVENTORY_SKEW_LONG")
        elif inventory < 0:
            reasons.append("INVENTORY_SKEW_SHORT")
        else:
            reasons.append("INVENTORY_NEUTRAL")
        if signals.toxicity_score > 0.5:
            reasons.append("ELEVATED_TOXICITY")

        return StrategyOutput(
            quote=Quote(
                symbol=self._symbol,
                timestamp_ns=timestamp_ns,
                bid=bid,
                ask=ask,
            ),
            reservation_price=reservation_price,
            half_spread=half_spread,
            reason_codes=reasons,
        )
