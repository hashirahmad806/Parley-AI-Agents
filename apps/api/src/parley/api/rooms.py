"""A room is one LangGraph thread: create it, stream it, decide, rewind."""

from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START
from langgraph.graph.state import CompiledStateGraph

from parley.api.events import (
    ApprovalEvent,
    NewRoom,
    ResearchEvent,
    RoomEvent,
    RoomView,
    ScenarioView,
    ScorecardEvent,
    TurnEvent,
    room_event,
)
from parley.domain.scenarios import SCENARIOS
from parley.domain.types import Style
from parley.graph.nodes import scorecard
from parley.graph.state import room_input

Values = dict[str, Any]
Record = Callable[[RoomView], Awaitable[None]]


def scenario_view(scenario_id: str) -> ScenarioView:
    return ScenarioView.model_validate(SCENARIOS[scenario_id])


def history(values: Values, pending: bool, finished: bool) -> list[RoomEvent]:
    """The public story so far, rebuilt from state (for page reloads)."""
    events: list[RoomEvent] = []
    if market := values.get("market"):
        events.append(ResearchEvent(type="research", **market))
    events += [TurnEvent(type="turn", index=i, **turn) for i, turn in enumerate(values.get("turns", []))]
    if pending:
        events.append(ApprovalEvent(type="approval_required", price=values["deal_price"]))
    if finished:
        events.append(ScorecardEvent(type="scorecard", **scorecard(values)))
    return events


class Rooms:
    def __init__(
        self,
        graph: CompiledStateGraph[Any, Any, Any, Any],
        max_rooms: int = 200,
        record: Record | None = None,
    ):
        self.graph = graph
        self.record = record
        self.max_rooms = max_rooms
        self.recent: deque[str] = deque()
        self.busy: set[str] = set()

    @staticmethod
    def config(room_id: str) -> RunnableConfig:
        return {"configurable": {"thread_id": room_id}, "recursion_limit": 60}

    async def create(self, new: NewRoom) -> str:
        room_id = uuid4().hex
        start = room_input(new.scenario_id, new.limit, new.style, new.target)
        await self.graph.aupdate_state(self.config(room_id), start, as_node=START)
        await self._forget_oldest(room_id)
        await self._record(room_id)
        return room_id

    async def _record(self, room_id: str) -> None:
        if self.record:
            await self.record(await self.view(room_id))

    async def _forget_oldest(self, newest: str) -> None:
        self.recent.append(newest)
        saver = self.graph.checkpointer
        while len(self.recent) > self.max_rooms and isinstance(saver, BaseCheckpointSaver):
            await saver.adelete_thread(self.recent.popleft())

    async def snapshot(self, room_id: str) -> tuple[Values, tuple[str, ...]]:
        state = await self.graph.aget_state(self.config(room_id))
        return dict(state.values), state.next

    async def view(self, room_id: str) -> RoomView:
        values, next_nodes = await self.snapshot(room_id)
        pending = next_nodes == ("approval",)
        finished = not next_nodes and values.get("status") in {"agreed", "no_deal"}
        return RoomView(
            room_id=room_id,
            scenario=scenario_view(values["scenario_id"]),
            limit=values["mandate"]["limit"],
            style=values["mandate"]["style"],
            status=values.get("status", "negotiating"),
            events=history(values, pending, finished),
        )

    async def stream(self, room_id: str, payload: Any) -> AsyncIterator[RoomEvent]:
        config = self.config(room_id)
        async for chunk in self.graph.astream(payload, config, stream_mode="custom", version="v2"):
            yield room_event.validate_python(chunk["data"])
        await self._record(room_id)
        values, next_nodes = await self.snapshot(room_id)
        if next_nodes == ("approval",):
            yield ApprovalEvent(type="approval_required", price=values["deal_price"])

    async def rewind(self, room_id: str, keep_turns: int, style: Style) -> bool:
        """Fork from the checkpoint with `keep_turns` messages; the original history is kept."""
        async for past in self.graph.aget_state_history(self.config(room_id)):
            if len(past.values.get("turns", [])) == keep_turns and past.next in {
                ("you_turn",),
                ("them_turn",),
            }:
                await self.graph.aupdate_state(
                    past.config, {"mandate": past.values["mandate"] | {"style": style}}
                )
                await self._record(room_id)
                return True
        return False
