# Sample Market Data

## Provenance
`data/sample/events.jsonl` is a **synthetic** deterministic dataset generated with `ScenarioGenerator(seed=42)` (`300` book snapshots + `300` trade events = `600` events total). It models normal, volatile, directional toxic-flow, and recovery regimes for local evaluation and reproducible benchmarking.

## Schema (`MarketEvent` JSONL)
Each line is a JSON object matching `market_maker.domain.MarketEvent`:
- `event_id`: unique string
- `symbol`: `"SAMPLE"`
- `event_type`: `"BOOK_SNAPSHOT"` | `"BOOK_DELTA"` | `"TRADE"`
- `timestamp_ns`: integer nanoseconds
- `sequence`: monotonically increasing integer
- `bids` / `asks`: list of `{"price": "<decimal>", "size": "<decimal>"}`
- `trade`: `{"price": "<decimal>", "size": "<decimal>", "side": "BUY"|"SELL", "timestamp_ns": <int>}` (for `TRADE` events)
