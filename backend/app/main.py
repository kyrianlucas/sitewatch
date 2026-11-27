"""Entry point of the SiteWatch backend."""

import logging

from fastapi import FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import Db
from app.routers import auth, entries, live, sensors, spaces, users

logger = logging.getLogger(__name__)

app = FastAPI(
    title="SiteWatch",
    description="Real-time confined space entry monitoring",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.include_router(auth.router)
app.include_router(spaces.router)
app.include_router(entries.router)
app.include_router(users.router)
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
