from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator

from market_maker.domain.enums import AgentMode


class AgentConfig(BaseModel):
    mode: AgentMode = AgentMode.REPLAY
    symbol: str = Field(default="SAMPLE", min_length=1)
    tick_size: Decimal = Field(default=Decimal("0.01"), gt=Decimal("0"))
    lot_size: Decimal = Field(default=Decimal("1"), gt=Decimal("0"))
    quote_refresh_ms: int = Field(default=100, ge=1)


class MarketDataConfig(BaseModel):
    max_staleness_ms: int = Field(default=500, ge=1)
    require_monotonic_sequence: bool = True


class StrategyConfig(BaseModel):
    base_half_spread_ticks: int = Field(default=2, ge=1)
    volatility_spread_multiplier: float = Field(default=1.0, ge=0.0)
    inventory_skew_coefficient: float = Field(default=0.1, ge=0.0)
    toxicity_spread_multiplier: float = Field(default=1.5, ge=0.0)
    toxicity_pause_threshold: float = Field(default=0.85, gt=0.0, le=1.0)
    toxicity_resume_threshold: float = Field(default=0.65, ge=0.0, lt=1.0)
    max_quote_size: Decimal = Field(default=Decimal("10"), gt=Decimal("0"))
    fair_value_microprice_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    horizon_seconds: float = Field(default=1.0, gt=0.0)

    @model_validator(mode="after")
    def _check_hysteresis(self) -> "StrategyConfig":
        if self.toxicity_resume_threshold >= self.toxicity_pause_threshold:
            raise ValueError("toxicity_resume_threshold must be less than toxicity_pause_threshold")
        return self


class SimulationConfig(BaseModel):
    seed: int = 42
    fee_per_unit: Decimal = Field(default=Decimal("0.0"), ge=Decimal("0"))
    latency_ms: int = Field(default=10, ge=0)


class RiskConfig(BaseModel):
    max_abs_inventory: Decimal = Field(default=Decimal("50"), gt=Decimal("0"))
    max_order_size: Decimal = Field(default=Decimal("10"), gt=Decimal("0"))
    max_open_orders_per_side: int = Field(default=1, ge=1)
    max_notional_exposure: Decimal = Field(default=Decimal("100000"), gt=Decimal("0"))
    max_daily_loss: Decimal = Field(default=Decimal("1000"), gt=Decimal("0"))
    kill_switch_enabled: bool = False

    @model_validator(mode="after")
    def _check_order_vs_inventory(self) -> "RiskConfig":
        if self.max_order_size > self.max_abs_inventory:
            raise ValueError("max_order_size cannot exceed max_abs_inventory")
        return self


class Settings(BaseModel):
    agent: AgentConfig = Field(default_factory=AgentConfig)
    market_data: MarketDataConfig = Field(default_factory=MarketDataConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in config file: {path}")
    return data


def load_settings(
    config_path: str | Path = "config/default.yaml",
    risk_config_path: str | Path | None = "config/risk_limits.yaml",
) -> Settings:
    raw: dict[str, Any] = _read_yaml(Path(config_path))
    if risk_config_path is not None:
        risk_path = Path(risk_config_path)
        if risk_path.exists():
            raw.update(_read_yaml(risk_path))
    settings = Settings.model_validate(raw)
    return settings
