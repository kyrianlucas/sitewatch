"""The audit log: read it page by page, or download it as a CSV file. Supervisors only."""

import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import Select, select

from app.audit import ACTIONS
from app.auth import require_supervisor
from app.database import Db
from app.models import AuditEvent
from app.schemas import AuditPage

router = APIRouter(prefix="/api/audit", tags=["audit"], dependencies=[Depends(require_supervisor)])

PAGE_SIZE = 100
LARGEST_ID = 2_147_483_647


@dataclass
class AuditFilters:
    """The same filters for the page and the download, so both always agree."""

    space_id: Annotated[int | None, Query(ge=1, le=LARGEST_ID)] = None
    action: Annotated[Literal[ACTIONS] | None, Query()] = None
    since: Annotated[datetime | None, Query(description="from this time (included)")] = None
    until: Annotated[datetime | None, Query(description="up to this time (not included)")] = None

    def apply(self, query: Select) -> Select:
        if self.space_id is not None:
            query = query.where(AuditEvent.space_id == self.space_id)
        if self.action is not None:
            query = query.where(AuditEvent.action == self.action)
        if self.since is not None:
            query = query.where(AuditEvent.created_at >= self.since)
        if self.until is not None:
            query = query.where(AuditEvent.created_at < self.until)
        # Newest first. Ids only go up, so they sort the same way as the times.
        return query.order_by(AuditEvent.id.desc())


Filters = Annotated[AuditFilters, Depends()]


@router.get("", response_model=AuditPage)
def list_events(
    db: Db,
    filters: Filters,
    before_id: Annotated[int | None, Query(ge=1, le=LARGEST_ID)] = None,
) -> dict:
    """One page of events, newest first. "Load more" asks again with before_id."""
    query = filters.apply(select(AuditEvent))
    if before_id is not None:
        query = query.where(AuditEvent.id < before_id)
    # Ask for one extra row: if it comes back, there is another page
    events = db.scalars(query.limit(PAGE_SIZE + 1)).all()
    more = len(events) > PAGE_SIZE
    events = events[:PAGE_SIZE]
    return {"events": events, "next_before_id": events[-1].id if more else None}


def _safe_for_spreadsheets(value: str) -> str:
    """Stop a cell being run as a formula when the file is opened in Excel.

    A worker named "=HYPERLINK(...)" would otherwise become a live formula.
    Starting the cell with ' makes the spreadsheet treat it as plain text.
    """
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def _csv(events: Sequence[AuditEvent]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "time_utc", "action", "by", "space", "worker", "details"])
    for event in events:
        row = [
            str(event.id),
            event.created_at.astimezone(UTC).isoformat(timespec="seconds"),
            event.action,
            event.actor_name,
            event.space_name or "",
            event.details.get("worker_name", ""),
            json.dumps(event.details, ensure_ascii=False, sort_keys=True),
        ]
        writer.writerow([_safe_for_spreadsheets(cell) for cell in row])
    return output.getvalue()


@router.get("/export.csv", response_class=Response)
def export_csv(db: Db, filters: Filters) -> Response:
    """Every matching event, for opening in a spreadsheet."""
    events = db.scalars(filters.apply(select(AuditEvent))).all()
    filename = f"sitewatch-audit-{datetime.now(UTC):%Y-%m-%d}.csv"
    return Response(
        # The invisible mark at the start (BOM) tells Excel the file is UTF-8,
        # so names like "Zoë" show correctly
        content="﻿" + _csv(events),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
