from market_maker.config.settings import Settings


class ConfigValidationError(ValueError):
    pass


def validate_settings(settings: Settings) -> Settings:
    if settings.strategy.max_quote_size > settings.risk.max_order_size:
        raise ConfigValidationError(
            "strategy.max_quote_size cannot exceed risk.max_order_size"
        )
    if settings.strategy.max_quote_size % settings.agent.lot_size != 0:
        raise ConfigValidationError(
            "strategy.max_quote_size must be a multiple of agent.lot_size"
        )
    if settings.risk.max_order_size % settings.agent.lot_size != 0:
        raise ConfigValidationError(
            "risk.max_order_size must be a multiple of agent.lot_size"
        )
    return settings
