import asyncio
import json
from pathlib import Path
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.domain import activity


POLL_SECONDS = 0.5
HEARTBEAT_SECONDS = 15


def _frame(event):
    return f"id: {event['sequence']}\nevent: activity\ndata: {json.dumps(event)}\n\n"


def _cursor(after: str | None, last_event_id: str | None):
    value = last_event_id if last_event_id is not None else after
    if value is None:
        return 0
    try:
        return int(value)
    except ValueError:
        return -1


def activity_routes(directory: Path, require_session):
    router = APIRouter(prefix="/v1/projects/{project_id}", dependencies=[Depends(require_session)])

    def read(function, *args):
        try:
            return function(directory, *args)
        except activity.ProjectNotFound:
            raise HTTPException(404, "project_not_found") from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "storage_unavailable") from None

    @router.get("/state")
    def state(project_id: str):
        return read(activity.get_state, project_id)

    @router.get("/activity")
    def activity_page(project_id: str, before: Annotated[int | None, Query(gt=0)] = None):
        return read(activity.list_activity, project_id, before)

    @router.get("/events")
    async def events(
        project_id: str, request: Request, after: str | None = None,
        last_event_id: Annotated[str | None, Header()] = None,
    ):
        cursor = _cursor(after, last_event_id)
        backlog = await asyncio.to_thread(read, activity.events_after, project_id, cursor)

        async def stream():
            nonlocal cursor
            if backlog is None:
                yield "event: reset\ndata: {}\n\n"
                return
            pending, idle = backlog, 0.0
            while True:
                for event in pending:
                    cursor = event["sequence"]
                    yield _frame(event)
                if pending:
                    idle = 0.0
                elif idle >= HEARTBEAT_SECONDS:
                    idle = 0.0
                    yield ": keep-alive\n\n"
                await asyncio.sleep(POLL_SECONDS)
                idle += POLL_SECONDS
                if await request.is_disconnected():
                    return
                try:
                    pending = await asyncio.to_thread(activity.events_after, directory, project_id, cursor) or []
                except (OSError, sqlite3.Error, activity.ProjectNotFound):
                    return  # The browser reconnects and reports the cause from the state endpoint.

        return StreamingResponse(stream(), media_type="text/event-stream")

    return router
