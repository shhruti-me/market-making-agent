import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

from market_maker.domain import QuoteDecision


@dataclass(frozen=True)
class DecisionRecord:
    timestamp_ns: int
    symbol: str
    fair_value: str
    bid_price: str | None
    bid_size: str | None
    ask_price: str | None
    ask_size: str | None
    inventory: str
    toxicity_score: float
    risk_status: str
    reason_codes: list[str]
    latency_ns: int

    @classmethod
    def from_decision(cls, decision: QuoteDecision, latency_ns: int) -> "DecisionRecord":
        return cls(
            timestamp_ns=decision.timestamp_ns,
            symbol=decision.symbol,
            fair_value=str(decision.fair_value),
            bid_price=str(decision.bid.price) if decision.bid else None,
            bid_size=str(decision.bid.size) if decision.bid else None,
            ask_price=str(decision.ask.price) if decision.ask else None,
            ask_size=str(decision.ask.size) if decision.ask else None,
            inventory=str(decision.inventory),
            toxicity_score=round(decision.toxicity_score, 6),
            risk_status=decision.risk_status.value,
            reason_codes=list(decision.reason_codes),
            latency_ns=latency_ns,
        )


class DecisionRecorder:
    def __init__(self) -> None:
        self._records: list[DecisionRecord] = []

    @property
    def records(self) -> list[DecisionRecord]:
        return self._records

    def record(self, decision: QuoteDecision, latency_ns: int) -> None:
        self._records.append(DecisionRecord.from_decision(decision, latency_ns))

    def to_jsonl(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as fh:
            for rec in self._records:
                fh.write(json.dumps(asdict(rec)) + "\n")
