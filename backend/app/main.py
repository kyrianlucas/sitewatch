"""Entry point of the SiteWatch backend."""

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db

logger = logging.getLogger(__name__)

app = FastAPI(
    title="SiteWatch",
    description="Real-time confined space entry monitoring",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)


@app.get("/api/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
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
