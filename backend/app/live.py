"""Live updates: pushes every change to every open page, over WebSockets.

How it works:
1. After a route saves a change, it calls space_changed() or reading_added().
2. One background worker thread handles those notices, strictly in order. For a
   changed space, it loads the newest copy from the database and sends it out.
3. Each open page (a "viewer") has its own small queue of messages waiting to go,
   so one slow page cannot hold up the others.

Because the worker handles everything in order, and always loads the newest
copy, the last message a page gets is never older than the last saved change.

Limitation: this only works with one backend process. Several processes would
need something shared between them, such as PostgreSQL LISTEN/NOTIFY or Redis.
"""

import asyncio
import logging
import queue
import threading
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on

from app.database import SessionLocal
from app.models import GasReading, Space
from app.schemas import ReadingOut, SpaceOut

logger = logging.getLogger(__name__)

# WebSocket close codes. 4000 to 4999 are free for apps to use.
CLOSE_LOGGED_OUT = 4401
CLOSE_TOO_SLOW = 1013  # "try again later"
CLOSE_SERVER_ERROR = 1011

# How many messages may wait for one page before we give up on it
VIEWER_QUEUE_SIZE = 100

Message = dict[str, Any]


class Viewer:
    """One open page. Created inside that page's WebSocket handler."""

    def __init__(self, token_hash: str) -> None:
        self.token_hash = token_hash
        self.messages: asyncio.Queue[Message] = asyncio.Queue(maxsize=VIEWER_QUEUE_SIZE)
        self.closed = asyncio.Event()
        self.close_code: int | None = None
        # Only the worker thread reads or changes this
        self.has_snapshot = False
        self._loop = asyncio.get_running_loop()

    # Safe to call from any thread

    def send(self, message: Message) -> None:
        self._call_soon(self._offer, message)

    def close(self, code: int) -> None:
        self._call_soon(self.close_now, code)

    # Only call these from the viewer's own event loop

    def close_now(self, code: int) -> None:
        if self.close_code is None:
            self.close_code = code
        self.closed.set()

    def _offer(self, message: Message) -> None:
        try:
            self.messages.put_nowait(message)
        except asyncio.QueueFull:
            # The page has stopped reading. Better to drop it (it will reconnect
            # and get a fresh snapshot) than to fill the server's memory.
            self.close_now(CLOSE_TOO_SLOW)

    def _call_soon(self, function, argument) -> None:
        try:
            self._loop.call_soon_threadsafe(function, argument)
        except RuntimeError:
            pass  # the page's event loop has already stopped, so it is gone anyway


def space_message(space: Space) -> Message:
    return {"type": "space", "space": SpaceOut.model_validate(space).model_dump(mode="json")}


def reading_message(reading: GasReading) -> Message:
    return {
        "type": "reading",
        "reading": ReadingOut.model_validate(reading).model_dump(mode="json"),
    }


def _load_space_message(space_id: int) -> Message | None:
    with SessionLocal() as db:
        space = db.get(Space, space_id)
        return space_message(space) if space else None


def _load_snapshot() -> Message:
    """Everything a page needs to draw itself from scratch."""
    with SessionLocal() as db:
        spaces = db.scalars(select(Space).order_by(Space.name)).all()
        # DISTINCT ON keeps only the first row for each space, which is the newest
        latest_readings = db.scalars(
            select(GasReading)
            .ext(distinct_on(GasReading.space_id))
            .order_by(GasReading.space_id, GasReading.recorded_at.desc(), GasReading.id.desc())
        ).all()
        return {
            "type": "snapshot",
            # Lets the page allow for its own clock being a little off
            "server_time": datetime.now(UTC).isoformat(),
            "spaces": [SpaceOut.model_validate(s).model_dump(mode="json") for s in spaces],
            "readings": [
                ReadingOut.model_validate(r).model_dump(mode="json") for r in latest_readings
            ],
        }


class LiveHub:
    def __init__(self) -> None:
        self._viewers: set[Viewer] = set()
        self._lock = threading.Lock()
        self._jobs: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._worker: threading.Thread | None = None

    # Called by the WebSocket handler

    def connect(self, viewer: Viewer) -> None:
        with self._lock:
            self._viewers.add(viewer)
        self._submit("snapshot", viewer)

    def disconnect(self, viewer: Viewer) -> None:
        with self._lock:
            self._viewers.discard(viewer)

    # Called by routes, after they commit

    def space_changed(self, space_id: int) -> None:
        self._submit("space", space_id)

    def reading_added(self, reading: GasReading) -> None:
        # Readings never change once saved, so no need to load them again
        self._submit("send", reading_message(reading))

    def session_ended(self, token_hash: str) -> None:
        """Close the live feed of a browser that has just logged out."""
        for viewer in self._current_viewers():
            if viewer.token_hash == token_hash:
                viewer.close(CLOSE_LOGGED_OUT)

    # The worker thread

    def _submit(self, kind: str, value: Any) -> None:
        with self._lock:
            # Started on first use, so it also works in tests without extra setup
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._work, name="live-hub", daemon=True)
                self._worker.start()
        self._jobs.put((kind, value))

    def _work(self) -> None:
        while True:
            kind, value = self._jobs.get()
            try:
                self._handle(kind, value)
            except Exception:
                # Probably the database is down. Close every feed: each page
                # will reconnect and get a fresh snapshot, so none stays out of date.
                logger.exception("Live update failed. Asking every page to reconnect.")
                for viewer in self._current_viewers():
                    viewer.close(CLOSE_SERVER_ERROR)

    def _handle(self, kind: str, value: Any) -> None:
        if kind == "snapshot":
            viewer: Viewer = value
            viewer.send(_load_snapshot())
            viewer.has_snapshot = True
        elif kind == "space":
            message = _load_space_message(value)
            if message:
                self._send_to_all(message)
        else:
            self._send_to_all(value)

    def _send_to_all(self, message: Message) -> None:
        for viewer in self._current_viewers():
            # A page still waiting for its snapshot can skip this: the snapshot
            # is loaded later, so it will already include this change
            if viewer.has_snapshot:
                viewer.send(message)

    def _current_viewers(self) -> list[Viewer]:
        with self._lock:
            return list(self._viewers)


hub = LiveHub()
