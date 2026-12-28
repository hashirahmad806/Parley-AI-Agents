"""The FastAPI app. Run: uv run uvicorn --factory parley.api.app:create_app"""

from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.sse import EventSourceResponse
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from parley.agents.contracts import Brains
from parley.api import deals
from parley.api.database import open_database
from parley.api.events import Decision, NewPractice, NewRoom, Rewind, RoomEvent, RoomView, ScenarioView
from parley.api.limits import RATE_LIMITS, said_plainly, too_many_requests
from parley.api.rooms import Record, Rooms, scenario_view
from parley.copilot.graph import build_copilot_graph
from parley.domain.scenarios import SCENARIOS
from parley.domain.strategy import within_limit
from parley.graph.build import build_graph
from parley.settings import Settings, make_brains


def get_rooms(request: Request) -> Rooms:
    return request.app.state.rooms


RoomsDep = Annotated[Rooms, Depends(get_rooms)]


async def existing_room(room_id: str, rooms: RoomsDep) -> str:
    values, _ = await rooms.snapshot(room_id)
    if not values:
        raise HTTPException(404, "No such room.")
    return room_id


async def claimed_room(
    room_id: Annotated[str, Depends(existing_room)], rooms: RoomsDep
) -> AsyncIterator[str]:
    """One run per room at a time; the claim lasts until the whole stream has been sent."""
    if room_id in rooms.busy:
        raise HTTPException(409, "This room is already running.")
    rooms.busy.add(room_id)
    try:
        yield room_id
    finally:
        rooms.busy.discard(room_id)


Claimed = Annotated[str, Depends(claimed_room)]


@asynccontextmanager
async def savers(
    checkpointer: BaseCheckpointSaver[Any] | None, settings: Settings
) -> AsyncGenerator[tuple[BaseCheckpointSaver[Any], BaseCheckpointSaver[Any], Record | None]]:
    """Where rooms and deals are kept, and where rooms are recorded.

    With a database (Supabase or Postgres) everything goes there. A deal can last days, so without
    one, deals go to a local file."""
    if checkpointer:
        yield checkpointer, checkpointer, None
    elif settings.database_url:
        async with open_database(settings.database_url) as (saver, archive):
            yield saver, saver, archive.save
    elif settings.deals_db:
        Path(settings.deals_db).parent.mkdir(parents=True, exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(settings.deals_db) as saver:
            yield InMemorySaver(), saver, None
    else:
        yield InMemorySaver(), InMemorySaver(), None


def create_app(
    brains: Brains | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    settings: Settings | None = None,
    record: Record | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    brains = brains or make_brains(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        async with savers(checkpointer, settings) as (room_saver, deal_saver, archive):
            app.state.rooms = Rooms(build_graph(brains, room_saver), settings.max_rooms, record or archive)
            app.state.deals = deals.Deals(build_copilot_graph(brains, deal_saver), settings.max_rooms)
            yield

    app = FastAPI(title="Parley", lifespan=lifespan)
    for limit in RATE_LIMITS:
        app.add_exception_handler(limit, too_many_requests)
    app.include_router(deals.router)
    app.include_router(deals.chat_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["content-type", "x-deal-key"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "brains": settings.brains}

    @app.get("/api/scenarios")
    def scenarios() -> list[ScenarioView]:
        return [scenario_view(scenario_id) for scenario_id in SCENARIOS]

    @app.post("/api/rooms", status_code=201)
    async def create_room(new: NewRoom, rooms: RoomsDep) -> RoomView:
        if not (scenario := SCENARIOS.get(new.scenario_id)):
            raise HTTPException(422, "Unknown scenario.")
        if not scenario["listing"] // 10 <= new.limit <= scenario["listing"] * 10:
            raise HTTPException(422, "That limit is out of range for this scenario.")
        if scenario["your_side"] == "sell" and new.limit > scenario["listing"]:
            raise HTTPException(422, "Your lowest price cannot be above your asking price.")
        return await rooms.view(await rooms.create(new))

    @app.post("/api/practice", status_code=201)
    async def create_practice(new: NewPractice, rooms: RoomsDep) -> RoomView:
        return await rooms.view(await rooms.practice(new))

    @app.get("/api/rooms/{room_id}")
    async def get_room(room_id: Annotated[str, Depends(existing_room)], rooms: RoomsDep) -> RoomView:
        return await rooms.view(room_id)

    @app.post("/api/rooms/{room_id}/run", response_class=EventSourceResponse)
    async def run(room_id: Claimed, rooms: RoomsDep) -> AsyncIterable[RoomEvent]:
        async for event in said_plainly(rooms.stream(room_id, None)):
            yield event

    async def decision_payload(decision: Decision, room_id: Claimed, rooms: RoomsDep) -> Command[Any]:
        values, next_nodes = await rooms.snapshot(room_id)
        if next_nodes != ("approval",):
            raise HTTPException(409, "There is no deal waiting for your answer.")
        if decision.action == "counter":
            mandate = values["mandate"]
            if decision.price is None or not within_limit(mandate["side"], decision.price, mandate["limit"]):
                raise HTTPException(422, "A counter offer must be within your limit.")
        return Command(resume=decision.model_dump())

    @app.post("/api/rooms/{room_id}/decision", response_class=EventSourceResponse)
    async def decide(
        room_id: Claimed, payload: Annotated[Any, Depends(decision_payload)], rooms: RoomsDep
    ) -> AsyncIterable[RoomEvent]:
        async for event in said_plainly(rooms.stream(room_id, payload)):
            yield event

    @app.post("/api/rooms/{room_id}/rewind")
    async def rewind(room_id: Claimed, body: Rewind, rooms: RoomsDep) -> RoomView:
        if not await rooms.rewind(room_id, body.keep_turns, body.style):
            raise HTTPException(422, "There is nothing to rewind to there.")
        return await rooms.view(room_id)

    return app
