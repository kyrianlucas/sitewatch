"""The live feed: one WebSocket per open page, through which the server pushes changes.

Messages the page receives (all JSON):
- {"type": "snapshot", ...}  first, with every space and the latest gas readings
- {"type": "space", "space": {...}}  a space changed (permit, people inside, limits)
- {"type": "reading", "reading": {...}}  a new set of gas levels arrived
"""

import contextlib

import anyio
from fastapi import APIRouter, WebSocket, status
from fastapi.concurrency import run_in_threadpool

from app.auth import SESSION_COOKIE, session_is_valid
from app.config import get_settings
from app.live import CLOSE_LOGGED_OUT, Viewer, hub
from app.security import hash_token

router = APIRouter()

# How often to check that the login has not expired while the page stays open
SESSION_CHECK_SECONDS = 30.0


@router.websocket("/api/live")
async def live_feed(websocket: WebSocket) -> None:
    # Browsers always say which website opened the connection. Refuse other
    # websites, so they cannot read the feed using a logged-in user's cookie.
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in get_settings().allowed_origins:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    token = websocket.cookies.get(SESSION_COOKIE)
    token_hash = hash_token(token) if token else None
    # The database lookup is ordinary blocking code, so run it on a worker thread
    if token_hash is None or not await run_in_threadpool(session_is_valid, token_hash):
        # A special code, so the page knows to show the login screen
        await websocket.close(code=CLOSE_LOGGED_OUT)
        return

    viewer = Viewer(token_hash)
    hub.connect(viewer)
    try:
        await _serve(websocket, viewer)
    finally:
        hub.disconnect(viewer)


async def _serve(websocket: WebSocket, viewer: Viewer) -> None:
    """Run until the page goes away, logs out, or falls too far behind."""

    async def send_messages() -> None:
        while True:
            await websocket.send_json(await viewer.messages.get())

    async def wait_for_page_to_leave() -> None:
        # The page never sends anything, but we must listen to notice it closing
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    async def check_login_still_valid() -> None:
        while True:
            await anyio.sleep(SESSION_CHECK_SECONDS)
            if not await run_in_threadpool(session_is_valid, viewer.token_hash):
                viewer.close_now(CLOSE_LOGGED_OUT)
                return

    # Run all four side by side. As soon as any one stops, stop the others too.
    # (A task group also cleans up properly if the server itself is shutting down.)
    async with anyio.create_task_group() as tasks:

        async def run_then_stop_all(job) -> None:
            # An error here just means the page has gone, so there is nothing to report
            with contextlib.suppress(Exception):
                await job()
            tasks.cancel_scope.cancel()

        for job in (
            send_messages,
            wait_for_page_to_leave,
            check_login_still_valid,
            viewer.closed.wait,
        ):
            tasks.start_soon(run_then_stop_all, job)

    if viewer.close_code is not None:
        # The page may already be gone, in which case there is nobody to tell
        with contextlib.suppress(Exception):
            await websocket.close(code=viewer.close_code)
