"""Entry point of the SiteWatch backend."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import Db
from app.routers import alarms, audit, auth, entries, live, sensors, spaces, users
from app.watcher import AlarmWatcher

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once when the server starts (before yield) and once when it stops (after)."""
    watcher = AlarmWatcher()
    watcher.start()
    yield
    watcher.stop()


app = FastAPI(
    title="SiteWatch",
    description="Real-time confined space entry monitoring",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(spaces.router)
app.include_router(entries.router)
app.include_router(users.router)
app.include_router(alarms.router)
app.include_router(audit.router)
app.include_router(sensors.router)
app.include_router(live.router)


@app.get("/api/health")
def health(db: Db) -> dict[str, str]:
    """Report whether the backend is running and can reach the database."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        # Log the details for us, but hide them from the outside world
        logger.exception("Health check could not reach the database")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from None
    return {"status": "ok", "database": "ok"}
