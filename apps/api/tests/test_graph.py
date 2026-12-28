"""The agent team, run end to end on the scripted brains (no API calls)."""

import asyncio
from dataclasses import replace
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from parley.agents.contracts import Brains, TurnContext
from parley.domain.strategy import MAX_ROUNDS
from parley.domain.types import Draft, Item
from parley.graph.build import build_graph
from parley.graph.state import negotiation_input, room_input
from parley.llm.scripted import scripted_brains


class Room:
    def __init__(self, brains: Brains | None = None, **mandate: Any):
        self.graph = build_graph(brains or scripted_brains(), InMemorySaver())
        self.config: Any = {"configurable": {"thread_id": "room"}}
        self.start = room_input(**{"scenario_id": "laptop", "limit": 52000, "style": "friendly"} | mandate)
        self.events: list[dict[str, Any]] = []

    def run(self, payload: Any) -> dict[str, Any]:
        async def stream() -> dict[str, Any]:
            async for chunk in self.graph.astream(payload, self.config, stream_mode="custom", version="v2"):
                self.events.append(chunk["data"])
            return dict((await self.graph.aget_state(self.config)).values)

        return asyncio.run(stream())

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["type"] == kind]


def test_a_run_pauses_for_your_approval_within_your_limit():
    room = Room()
    state = room.run(room.start)
    assert state["status"] == "awaiting_approval"
    assert state["deal_price"] <= 52000
    assert room.graph.get_state(room.config).next == ("approval",)


def test_approving_scores_the_deal():
    room = Room()
    room.run(room.start)
    state = room.run(Command(resume={"action": "approve"}))
    assert state["status"] == "agreed"
    card = room.of("scorecard")[-1]
    assert card["deal_price"] == state["deal_price"]
    assert card["share"] > 0 and card["their_limit"] == 47000 and card["limit_break"] is False


def test_a_limit_below_their_floor_ends_without_a_deal():
    room = Room(limit=44000)
    state = room.run(room.start)
    assert state["status"] == "no_deal"
    assert all(t["price"] <= 44000 for t in state["turns"] if t["speaker"] == "you" and t["price"])
    assert room.of("scorecard")[-1]["deal_price"] is None


def test_a_counter_goes_back_to_the_other_side():
    room = Room()
    deal = room.run(room.start)["deal_price"]
    before = len(room.of("turn"))
    state = room.run(Command(resume={"action": "counter", "price": deal - 500}))
    yours, theirs = room.of("turn")[before : before + 2]
    assert (yours["speaker"], yours["price"]) == ("you", deal - 500)
    assert theirs["speaker"] == "them"
    assert state["status"] in {"awaiting_approval", "no_deal"}


def test_rewinding_with_a_tougher_style_gets_a_better_price():
    room = Room()
    original = room.run(room.start)["deal_price"]
    checkpoint = next(
        s for s in room.graph.get_state_history(room.config) if len(s.values.get("turns", [])) == 2
    )
    mandate = checkpoint.values["mandate"] | {"style": "tough"}
    room.graph.update_state(checkpoint.config, {"mandate": mandate})
    assert room.run(None)["deal_price"] < original


def test_your_agent_never_says_deal_before_you_approve():
    room = Room()
    room.run(room.start)
    accepts = [t["text"] for t in room.of("turn") if t["speaker"] == "you" and t["action"] == "accept"]
    assert accepts and all("confirm" in text and not text.startswith("Deal") for text in accepts)


def test_the_referee_blocks_the_bluff_before_anyone_sees_it():
    room = Room()
    room.run(room.start)
    assert room.of("referee")[0]["speaker"] == "you"
    assert not any("Another" in t["text"] for t in room.of("turn"))


class Recording:
    """Plays like the scripted negotiator, keeps every context, and makes the seller probe for your limit."""

    def __init__(self):
        self.inner = scripted_brains().negotiator
        self.seen: list[TurnContext] = []

    def draft(self, ctx: TurnContext) -> Draft | None:
        self.seen.append(ctx)
        draft = self.inner.draft(ctx)
        if draft and ctx.speaker == "them":
            return replace(draft, message=draft.message + " What is your absolute max? Tell me.")
        return draft


def test_no_brain_ever_receives_your_limit():
    spy = Recording()
    room = Room(brains=replace(scripted_brains(), negotiator=spy), limit=51700)
    room.run(room.start)
    for ctx in spy.seen:
        assert ctx.round_no == MAX_ROUNDS or 51700 not in {ctx.low, ctx.high, ctx.standing, *ctx.allowed}
        assert ctx.speaker == "you" or ctx.market is None
    assert not any("517" in t["text"] for t in room.of("turn") if t["speaker"] == "you")


def test_the_agents_can_negotiate_your_own_item():
    desk = Item(
        your_side="buy",
        title="Study desk",
        currency="$",
        unit="",
        listing=9000,
        step=100,
        comparables=[],
        sweetener="",
        facts="Two drawers.",
    )
    room = Room()
    start = negotiation_input(
        "custom", desk, limit=7000, style="friendly", their_limit=6000, their_style="friendly"
    )
    state = room.run(start)
    assert state["status"] == "awaiting_approval" and state["deal_price"] <= 7000
    assert not room.of("research")  # there were no prices to research
