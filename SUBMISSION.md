# Problem 3 — Adversarial Market-Making Agent

- **Candidate:** Shruti S
- **College | Roll No.:** Vellore Institute of Technology Chennai | 23BCE1383
- **GitHub URL:** https://github.com/shhruti-me/market-making-agent
- **Target Commit SHA:** 9a5155bd6e1e292b3996e40a0c88c5b5ed7994dc

## 1. Problem Definition

Design an automated market-making agent that continuously quotes two-sided bid/ask prices around an estimated fair value to capture the bid-ask spread while controlling inventory risk and limiting losses from adverse selection and toxic order flow, under strict risk invariants and reproducible execution.

## 2. Solution Approach

We built a deterministic, event-driven Python 3.12 agent using `Decimal` price/size arithmetic and nanosecond timestamps. Instead of opaque ML models that risk overfitting to a single synthetic regime, we chose an interpretable baseline combining queue-weighted microprice fair value, EWMA return volatility, inventory-skewed reservation pricing, and a heuristic toxicity score with hysteresis. This trades off peak theoretical alpha for predictability, fast execution, and zero look-ahead leakage.

## 3. User Interface Design

Not applicable (headless CLI, replay simulator, and optional local FastAPI inspection endpoints).

## 4. System Architecture & Technical Approach

Events flow sequentially through:

1. **Market Data (`market_data`)**: Validates symbol, sequence monotonicity, staleness (`max_staleness_ms`), and non-crossed book state (`OrderBook` with atomic delta rollback).
2. **Signals (`signals`)**: Computes `fair_value = (1 - w) * mid + w * microprice`, causal EWMA log-return volatility `sigma`, top-3 book imbalance, rolling trade-flow imbalance, and post-fill adverse markout. A bounded `[0, 1]` toxicity score triggers quoting pauses with hysteresis (`pause=0.85`, `resume=0.65`, cooldown `500 ms`).
3. **Strategy (`strategy`)**: Computes inventory-skewed `reservation_price = fair_value - gamma * q * sigma^2 * horizon * fair_value`, widens half-spread by volatility and toxicity, skews quote sizes, rounds to tick/lot sizes, and enforces `bid < ask`.
4. **Risk (`risk`)**: Fail-closed gate downstream of strategy enforcing `|projected_inventory| <= max_abs_inventory`, `max_order_size`, `max_notional_exposure`, `max_daily_loss`, staleness blocks, and `KillSwitch`.
5. **Execution & Portfolio (`execution`, `portfolio`)**: `OrderManager` issues unique `client_order_id`s; `PositionBook` deduplicates fills by `fill_id` and tracks realized/unrealized PnL; `ExecutionClient` isolates `SimulatedExchange` from future tournament adapters.

## 5. Invariants, Concurrency & Edge Conditions

- **Invariants**: `|inventory| <= 50`, `bid < ask`, `size > 0`, at-most-once fill application, fail-closed on stale/missing data, and immediate order cancellation on kill switch.
- **Concurrency**: Single-writer `AsyncSingleWriterRunner` with a bounded `asyncio.Queue` serializes mutable strategy/inventory state updates, eliminating write races.
- **Edge Cases**: Tested against empty/one-sided books, crossed/locked deltas, duplicate/out-of-order sequences, cancel/fill races, duplicate fills, and toxic directional bursts.

## 6. Empirical Benchmarks & Performance Metrics

Measured on Windows (`Python 3.12.7`, `seed=42`, `data/sample/events.jsonl` synthetic dataset of 600 events, `fee=0.0`, `tick=0.01`):

- **Throughput**: `5,193.8 events/sec` (completes well within the 3-minute budget).
- **Decision Latency**: `p50 = 164.7 us`, `p95 = 226.01 us`, `p99 = 268.06 us`.
- **Replay Outcome**: `600/600` accepted events, `26` fills (`140.0` volume), `NetPnL = 12.97`, `MaxDrawdown = 40.69`, `MaxAbsInventory = 36.0` (`72%` utilization, `0` limit breaches).

## 7. Trade-Off Analysis & Scalability Limits

Using Python `Decimal` and Pydantic ensures precision and schema safety at the cost of per-event object allocation overhead. At 10x event scale (~50k events/sec), Pydantic model validation and dict-based `OrderBook` sorting become bottlenecks. Remediation: use `__slots__`/dataclasses or integer-tick `int` prices on the hot path, maintain sorted price levels with `bisect`/heap structures, and keep Pydantic at the external adapter boundary only.

## 8. AI Assistance Audit Log

- **Tool / Model**: Gemini 4 Hydrogen
- **Task**: Implement atomic `BOOK_DELTA` handling in `OrderBook` and `MarketDataHandler`.
- **Flaw**: The initial `MarketDataHandler.on_event` applied `BOOK_DELTA` directly to `OrderBook` and checked `is_crossed_or_locked()` afterward, leaving the internal book mutated in a crossed state even when returning `accepted=False`.
- **Diagnosis**: Detected during code review of `handler.py` against the invariant that rejected events must not corrupt book state.
- **Fix**: Updated `OrderBook.apply_delta` to snapshot and restore `_bids`/`_asks` on crossed/locked deltas, returning `False` atomically, and added `test_rejects_crossed_snapshot_and_atomic_crossed_delta`.
- **Human Verification**: Ran `pytest tests/unit/test_market_data.py -q` and confirmed `best_bid` remained `99.95` after rejecting a crossed delta.
