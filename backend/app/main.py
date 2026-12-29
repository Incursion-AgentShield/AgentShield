from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import eval as eval_routes
from app.api.routes import gmail as gmail_routes
from app.api.routes import health, policy, runs, ws
from app.core.config import settings
from app.core.logging import setup_logging
from app.storage import audit


@asynccontextmanager
async def lifespan(_app):
    setup_logging(settings.log_level)
    audit.init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="AgentShield", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["*"], allow_headers=["*"])
    for r in (health.router, runs.router, eval_routes.router, gmail_routes.router, policy.router, ws.router):
        app.include_router(r)
    return app


app = create_app()
