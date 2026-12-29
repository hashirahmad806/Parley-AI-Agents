"""A room is one LangGraph thread: create it, stream it, decide, rewind."""

from collections import deque
from collections.abc import AsyncIterable, AsyncIterator, Awaitable, Callable
from typing import Any
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START
from langgraph.graph.state import CompiledStateGraph

from parley.api.events import (
    ApprovalEvent,
    EndEvent,
    ErrorEvent,
    NewPractice,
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
from parley.domain.strategy import price_step
from parley.domain.types import Item, Style
from parley.graph.nodes import scorecard
from parley.graph.state import negotiation_input, room_input
from parley.graph.turn import out_of_quota

Values = dict[str, Any]
Record = Callable[[RoomView], Awaitable[None]]


def scenario_view(scenario_id: str) -> ScenarioView:
    return ScenarioView.model_validate(SCENARIOS[scenario_id])


def item_view(values: Values) -> ScenarioView:
    """The room's item: a demo scenario, or your own."""
    if (scenario_id := values["scenario_id"]) in SCENARIOS:
        return scenario_view(scenario_id)
    own = {"id": scenario_id, "default_limit": values["mandate"]["limit"]}
    return ScenarioView.model_validate(values["item"] | own)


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


async def to_the_end[E](events: AsyncIterable[E]) -> AsyncIterator[E | ErrorEvent | EndEvent]:
    """A stream always says how it stopped: "end", or why it could not finish."""
    try:
        async for event in events:
            yield event
    except Exception as error:
        if not out_of_quota(error):
            raise
        yield ErrorEvent(type="error", text="The free AI limit is used up for now. Please try again later.")
    else:
        yield EndEvent(type="end")


class Threads:
    """One LangGraph thread per conversation; only the newest `keep` are kept."""

    def __init__(self, graph: CompiledStateGraph[Any, Any, Any, Any], keep: int = 200):
        self.graph = graph
        self.keep = keep
        self.recent: deque[str] = deque()
        self.busy: set[str] = set()

    @staticmethod
    def config(thread_id: str) -> RunnableConfig:
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": 60}

    async def open(self, start: Values) -> str:
        thread_id = uuid4().hex
        await self.graph.aupdate_state(self.config(thread_id), start, as_node=START)
        await self._forget_oldest(thread_id)
        return thread_id

    async def _forget_oldest(self, newest: str) -> None:
        self.recent.append(newest)
        saver = self.graph.checkpointer
        while len(self.recent) > self.keep and isinstance(saver, BaseCheckpointSaver):
            await saver.adelete_thread(self.recent.popleft())

    async def snapshot(self, thread_id: str) -> tuple[Values, tuple[str, ...]]:
        state = await self.graph.aget_state(self.config(thread_id))
        return dict(state.values), state.next


class Rooms(Threads):
    def __init__(
        self,
        graph: CompiledStateGraph[Any, Any, Any, Any],
        max_rooms: int = 200,
        record: Record | None = None,
    ):
        super().__init__(graph, max_rooms)
        self.record = record

    async def _record(self, room_id: str) -> None:
        if self.record:
            await self.record(await self.view(room_id))

    async def create(self, new: NewRoom) -> str:
        room_id = await self.open(room_input(new.scenario_id, new.limit, new.style, new.target))
        await self._record(room_id)
        return room_id

    async def practice(self, new: NewPractice) -> str:
        """Your own item, with an AI playing the other side."""
        item = Item(
            your_side=new.side,
            title=new.title,
            currency=new.currency,
            unit="",
            listing=new.asking,
            step=price_step(new.asking),
            comparables=new.comparables,
            sweetener="",
            facts=f"{new.title}. {new.listing_text}".strip(),
        )
        start = negotiation_input(
            "custom",
            item,
            limit=new.limit,
            style=new.style,
            their_limit=new.their_limit,
            their_style="friendly",
        )
        room_id = await self.open(start)
        await self._record(room_id)
        return room_id

    async def view(self, room_id: str) -> RoomView:
        values, next_nodes = await self.snapshot(room_id)
        pending = next_nodes == ("approval",)
        finished = not next_nodes and values.get("status") in {"agreed", "no_deal"}
        return RoomView(
            room_id=room_id,
            scenario=item_view(values),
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
