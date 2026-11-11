from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from hyperion.auth.routes import router as auth_router
from hyperion.config import get_settings
from hyperion.db import dispose_engine
from hyperion.gog.routes import router as gog_router
from hyperion.observability.logging import configure_logging
from hyperion.observability.middleware import AccessLogMiddleware
from hyperion.psn.routes import router as psn_router
from hyperion.redis_client import close_redis, get_redis
from hyperion.routes.catalog import router as catalog_router
from hyperion.routes.decision import router as decision_router
from hyperion.routes.exclusions import router as exclusions_router
from hyperion.routes.favourites import router as favourites_router
from hyperion.routes.health import router as health_router
from hyperion.routes.library import router as library_router
from hyperion.routes.me import router as me_router
from hyperion.routes.preferences import router as preferences_router
from hyperion.routes.profile import router as profile_router
from hyperion.routes.recommend import router as recommend_router
from hyperion.routes.recommendation_events import router as recommendation_events_router
from hyperion.routes.recommendation_runs import router as recommendation_runs_router
from hyperion.routes.sync import router as sync_router
from hyperion.security.csrf import router as csrf_router
from hyperion.xbox.routes import router as xbox_router

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    from hyperion.db import get_sessionmaker
    from hyperion.privacy.service import reconcile_erasure

    try:
        await reconcile_erasure(get_sessionmaker(), get_redis())
        async with httpx.AsyncClient(timeout=10.0) as client:
            app.state.http_client = client
            yield
    finally:
        await close_redis()
        await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(title="Hyperion", version="0.1.0", lifespan=lifespan)

    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[get_settings().frontend_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(me_router)
    app.include_router(csrf_router)
    app.include_router(recommend_router)
    app.include_router(profile_router)
    app.include_router(sync_router)
    app.include_router(psn_router)
    app.include_router(xbox_router)
    app.include_router(gog_router)
    app.include_router(recommendation_runs_router)
    app.include_router(recommendation_events_router)
    app.include_router(preferences_router)
    app.include_router(library_router)
    app.include_router(exclusions_router)
    app.include_router(favourites_router)
    app.include_router(decision_router)
    app.include_router(catalog_router)

    return app
