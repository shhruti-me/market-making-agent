from fastapi import FastAPI

from market_maker import __version__
from market_maker.api.routes import router
from market_maker.config import Settings, load_settings, validate_settings
from market_maker.simulation import MarketMakerAgent


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = validate_settings(settings or load_settings())
    app = FastAPI(title="Yubi Adversarial Market-Making Agent", version=__version__)
    app.state.settings = cfg
    app.state.agent = MarketMakerAgent(cfg)
    app.state.simulations = {}
    app.state.ready = True
    app.include_router(router)
    return app
