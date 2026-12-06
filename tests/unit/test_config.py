from decimal import Decimal
import pytest
from pydantic import ValidationError

from market_maker.config import (
    ConfigValidationError,
    RiskConfig,
    Settings,
    StrategyConfig,
    load_settings,
    validate_settings,
)


def test_load_default_settings():
    settings = load_settings("config/default.yaml", "config/risk_limits.yaml")
    validated = validate_settings(settings)
    assert validated.agent.symbol == "SAMPLE"
    assert validated.agent.tick_size == Decimal("0.01")
    assert validated.risk.max_abs_inventory == Decimal("50")


def test_strategy_hysteresis_validation():
    with pytest.raises(ValidationError):
        StrategyConfig(toxicity_pause_threshold=0.7, toxicity_resume_threshold=0.7)
    with pytest.raises(ValidationError):
        StrategyConfig(toxicity_pause_threshold=0.6, toxicity_resume_threshold=0.8)


def test_risk_order_size_vs_inventory():
    with pytest.raises(ValidationError):
        RiskConfig(max_abs_inventory=Decimal("10"), max_order_size=Decimal("20"))


def test_cross_config_validation():
    settings = Settings()
    settings.strategy.max_quote_size = Decimal("20")
    settings.risk.max_order_size = Decimal("10")
    with pytest.raises(ConfigValidationError):
        validate_settings(settings)


def test_lot_size_multiple_validation():
    settings = Settings()
    settings.agent.lot_size = Decimal("2")
    settings.strategy.max_quote_size = Decimal("5")
    with pytest.raises(ConfigValidationError):
        validate_settings(settings)
