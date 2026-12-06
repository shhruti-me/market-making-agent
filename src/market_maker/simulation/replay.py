from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import time

from market_maker.analytics import MetricsCollector, RunMetrics
from market_maker.config import Settings
from market_maker.domain import (
    EventType,
    MarketEvent,
    MarketSnapshot,
    QuoteDecision,
    QuoteSide,
    RiskStatus,
    Side,
)
from market_maker.execution import ExecutionClient, OrderManager, SimulatedExchange
from market_maker.market_data import MarketDataHandler
from market_maker.observability import DecisionRecorder
from market_maker.portfolio import PnLCalculator, PositionBook
from market_maker.risk import RiskManager
from market_maker.signals import (
    FairValueModel,
    ImbalanceEstimator,
    SignalBundle,
    ToxicityModel,
    VolatilityEstimator,
)
from market_maker.strategy import MarketMakingStrategy


@dataclass(frozen=True)
class ReplayResult:
    metrics: RunMetrics
    recorder: DecisionRecorder
    position_book: PositionBook


class MarketMakerAgent:
    def __init__(
        self,
        settings: Settings,
        execution_client: ExecutionClient | None = None,
    ) -> None:
        self.settings = settings
        self.market_data = MarketDataHandler(settings.agent.symbol, settings.market_data)
        self.fair_value = FairValueModel(settings.strategy.fair_value_microprice_weight)
        self.volatility = VolatilityEstimator()
        self.imbalance = ImbalanceEstimator()
        self.toxicity = ToxicityModel(
            pause_threshold=settings.strategy.toxicity_pause_threshold,
            resume_threshold=settings.strategy.toxicity_resume_threshold,
        )
        self.strategy = MarketMakingStrategy(
            agent_config=settings.agent,
            strategy_config=settings.strategy,
            risk_config=settings.risk,
            fee_per_unit=settings.simulation.fee_per_unit,
        )
        self.risk_manager = RiskManager(settings.risk)
        self.position_book = PositionBook(settings.agent.symbol)
        self.pnl_calc = PnLCalculator()
        self.order_manager = OrderManager()
        self.execution = execution_client or SimulatedExchange(
            fee_per_unit=settings.simulation.fee_per_unit
        )
        self.recorder = DecisionRecorder()
        self.metrics = MetricsCollector(max_abs_inventory=settings.risk.max_abs_inventory)
        self._last_snapshot: MarketSnapshot | None = None

    @property
    def last_snapshot(self) -> MarketSnapshot | None:
        return self._last_snapshot

    def _cancel_all_open(self, timestamp_ns: int) -> None:
        for order in self.order_manager.open_orders():
            res = self.execution.cancel_order(order.client_order_id)
            if res.cancelled:
                self.order_manager.on_cancel(order.client_order_id, timestamp_ns)

    def _submit_side(self, side: Side, quote_side: QuoteSide, timestamp_ns: int) -> None:
        order = self.order_manager.create_order(
            symbol=self.settings.agent.symbol,
            side=side,
            price=quote_side.price,
            size=quote_side.size,
            timestamp_ns=timestamp_ns,
        )
        ack = self.execution.submit_order(order)
        if ack.accepted and ack.exchange_order_id is not None:
            self.order_manager.on_ack(order.client_order_id, ack.exchange_order_id, timestamp_ns)
        else:
            self.order_manager.on_reject(order.client_order_id, timestamp_ns)

    def step(
        self,
        event: MarketEvent,
        current_timestamp_ns: int | None = None,
    ) -> QuoteDecision | None:
        t0 = time.perf_counter_ns()
        md_res = self.market_data.on_event(event, current_timestamp_ns=current_timestamp_ns)
        self.metrics.record_event(md_res.accepted)

        if not md_res.accepted or md_res.snapshot is None:
            if md_res.reason == "STALE_EVENT":
                self._cancel_all_open(event.timestamp_ns)
            return None

        snapshot = md_res.snapshot
        self._last_snapshot = snapshot

        if event.event_type == EventType.TRADE and event.trade is not None:
            self.imbalance.record_trade(event.trade, event.timestamp_ns)

        if isinstance(self.execution, SimulatedExchange):
            fills = self.execution.match_snapshot(snapshot)
            for fill in fills:
                if self.order_manager.on_fill(fill):
                    self.position_book.apply_fill(fill)
                    self.toxicity.record_fill(
                        fill.fill_id, fill.side, fill.price, fill.timestamp_ns
                    )
                    self.metrics.record_fill(fill, snapshot.mid_price)

        fv = self.fair_value.estimate(snapshot)
        vol = self.volatility.update(snapshot.mid_price)
        book_imb = self.imbalance.book_imbalance(snapshot)
        trade_imb, trade_int = self.imbalance.trade_imbalance(snapshot.timestamp_ns)
        tox_score = self.toxicity.evaluate(
            snapshot=snapshot,
            volatility=vol,
            book_imbalance=book_imb,
            trade_imbalance=trade_imb,
            trade_intensity=trade_int,
            now_ns=snapshot.timestamp_ns,
        )
        signals = SignalBundle(
            fair_value=fv,
            volatility=vol,
            book_imbalance=book_imb,
            trade_imbalance=trade_imb,
            toxicity_score=tox_score,
            is_toxic_paused=self.toxicity.is_paused,
        )

        strat_out = self.strategy.compute_quote(
            signals=signals,
            inventory=self.position_book.quantity,
            timestamp_ns=snapshot.timestamp_ns,
        )

        self._cancel_all_open(snapshot.timestamp_ns)

        pnl_snap = self.pnl_calc.compute(self.position_book, snapshot.mid_price)
        is_stale = (
            self.market_data.is_stale(current_timestamp_ns)
            if current_timestamp_ns is not None
            else False
        )
        risk_res = self.risk_manager.evaluate_quote(
            quote=strat_out.quote,
            current_inventory=self.position_book.quantity,
            total_pnl=pnl_snap.net_pnl,
            reference_price=fv or snapshot.mid_price,
            is_market_stale=is_stale,
            open_buy_size=Decimal("0"),
            open_sell_size=Decimal("0"),
            open_buy_count=0,
            open_sell_count=0,
        )

        approved = risk_res.approved_quote
        if risk_res.status == RiskStatus.APPROVED:
            if approved.bid is not None:
                self._submit_side(Side.BUY, approved.bid, snapshot.timestamp_ns)
            if approved.ask is not None:
                self._submit_side(Side.SELL, approved.ask, snapshot.timestamp_ns)

        decision = QuoteDecision(
            symbol=self.settings.agent.symbol,
            timestamp_ns=snapshot.timestamp_ns,
            fair_value=fv if fv is not None else Decimal("1"),
            bid=approved.bid,
            ask=approved.ask,
            inventory=self.position_book.quantity,
            toxicity_score=tox_score,
            risk_status=risk_res.status,
            reason_codes=strat_out.reason_codes + risk_res.reason_codes,
        )

        latency_ns = time.perf_counter_ns() - t0
        self.recorder.record(decision, latency_ns)
        self.metrics.record_quote(
            has_bid_or_ask=(approved.bid is not None or approved.ask is not None),
            latency_ns=latency_ns,
        )
        self.metrics.record_state(pnl_snap, snapshot.mid_price, snapshot.timestamp_ns)
        return decision


class ReplayEngine:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @staticmethod
    def load_events_jsonl(path: str | Path) -> list[MarketEvent]:
        events: list[MarketEvent] = []
        with Path(path).open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                events.append(MarketEvent.model_validate_json(stripped))
        return events

    @staticmethod
    def save_events_jsonl(events: list[MarketEvent], path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            for ev in events:
                fh.write(ev.model_dump_json() + "\n")

    def run_events(self, events: list[MarketEvent]) -> ReplayResult:
        agent = MarketMakerAgent(self._settings)
        t_start = time.perf_counter_ns()
        for event in events:
            agent.step(event)
        elapsed_s = max(1e-9, (time.perf_counter_ns() - t_start) / 1_000_000_000.0)
        metrics = agent.metrics.finalize(elapsed_seconds=elapsed_s)
        return ReplayResult(
            metrics=metrics,
            recorder=agent.recorder,
            position_book=agent.position_book,
        )

    def run_jsonl(self, path: str | Path) -> ReplayResult:
        events = self.load_events_jsonl(path)
        return self.run_events(events)
