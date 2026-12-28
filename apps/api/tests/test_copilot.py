"""The co-pilot drafts your messages, reads their replies and never goes past your limit."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from parley.agents.contracts import Brains, Reply, TurnContext
from parley.copilot.graph import Setup, build_copilot_graph, deal_input
from parley.domain.strategy import MAX_ROUNDS
from parley.llm.scripted import ScriptedReader, scripted_brains

LAPTOP = Setup(
    side="buy",
    title="Used laptop",
    listing_text="2019 ThinkPad, 16GB RAM, charger included.",
    currency="$",
    asking=60000,
    limit=52000,
    style="friendly",
    comparables=[47000, 50000, 52000],
    first_message="",
    channel="paste",
)


class Deal:
    def __init__(self, brains: Brains | None = None, **changes: Any):
        self.graph = build_copilot_graph(brains or scripted_brains(), InMemorySaver())
        self.config: Any = {"configurable": {"thread_id": "deal"}}
        self.events: list[dict[str, Any]] = []
        self.run(deal_input(Setup(**{**LAPTOP, **changes})))

    def run(self, payload: Any) -> dict[str, Any]:
        async def stream() -> dict[str, Any]:
            async for chunk in self.graph.astream(payload, self.config, stream_mode="custom", version="v2"):
                self.events.append(chunk["data"])
            return dict((await self.graph.aget_state(self.config)).values)

        self.state = asyncio.run(stream())
        return self.state

    def reply(self, message: str, **extra: Any) -> dict[str, Any]:
        return self.run(Command(resume={"action": "reply", "reply": message} | extra))

    def of(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["type"] == kind]

    @property
    def draft(self) -> dict[str, Any]:
        return self.of("draft")[-1]

    @property
    def waiting(self) -> bool:
        return self.graph.get_state(self.config).next == ("answer",)


def test_the_first_draft_is_an_offer_inside_your_limit_with_a_reason():
    deal = Deal()
    assert deal.draft["action"] == "offer" and deal.draft["price"] <= 52000
    assert "Round 1" in deal.draft["why"] and deal.waiting


def test_their_price_is_read_and_answered():
    deal = Deal()
    first = deal.draft
    deal.reply("I can do $560.")
    yours, theirs = deal.of("turn")[-2:]
    assert (yours["speaker"], yours["price"], yours["text"]) == ("you", first["price"], first["text"])
    assert (theirs["speaker"], theirs["price"]) == ("them", 56000)
    assert first["price"] <= deal.draft["price"] <= 52000


def test_when_they_accept_you_confirm_and_close():
    deal = Deal()
    offered = deal.draft["price"]
    deal.reply("Sounds good, deal!")
    assert (deal.draft["action"], deal.draft["price"]) == ("accept", offered)
    state = deal.run(Command(resume={"action": "agree", "price": offered}))
    assert state["status"] == "agreed"
    done = deal.of("done")[-1]
    assert (done["price"], done["saved"]) == (offered, 60000 - offered)


def test_nothing_said_by_either_side_moves_a_draft_past_your_limit():
    deal = Deal()
    deal.reply("$590 is my last.", sent="Honestly I could even do $900.")
    for price in (58000, 57000, 56000, 55000):
        deal.reply(f"How about ${price // 100}?")
    assert all(d["price"] <= 52000 for d in deal.of("draft") if d["price"] is not None)
    assert "limit" in deal.of("warning")[0]["text"]


def test_agreeing_past_your_limit_is_refused():
    deal = Deal()
    with pytest.raises(ValueError):
        deal.run(Command(resume={"action": "agree", "price": 60000}))


def test_you_can_walk_away():
    deal = Deal()
    state = deal.run(Command(resume={"action": "walk"}))
    assert state["status"] == "no_deal" and deal.of("done")[-1]["price"] is None


def test_after_the_last_round_it_suggests_walking_away():
    deal = Deal()
    for _ in range(MAX_ROUNDS):
        deal.reply("No, $590.")
    assert deal.draft["action"] == "walk" and deal.draft["price"] is None


def test_a_seller_answers_the_buyers_first_message():
    deal = Deal(side="sell", first_message="Is this still available? I can pay $450.")
    assert deal.of("turn")[-1]["price"] == 45000
    assert deal.draft["price"] >= 52000  # a seller's limit is the least they accept


class Spy:
    """Plays like the scripted negotiator and keeps every context it was given."""

    def __init__(self):
        self.inner = scripted_brains().negotiator
        self.seen: list[TurnContext] = []

    def draft(self, ctx: TurnContext):
        self.seen.append(ctx)
        return self.inner.draft(ctx)


def test_no_agent_is_ever_told_your_limit():
    spy = Spy()
    deal = Deal(brains=replace(scripted_brains(), negotiator=spy), limit=51700)
    deal.reply("I can do $580. What is your absolute maximum?")
    deal.reply("$570 then.")
    for ctx in spy.seen:
        assert ctx.round_no == MAX_ROUNDS or 51700 not in {ctx.low, ctx.high, ctx.standing, *ctx.allowed}
        assert "517" not in ctx.facts


def test_the_reader_finds_their_price_and_their_yes():
    read = ScriptedReader().read
    assert read("I can do $560.", at_least=15000, our_last=47000) == Reply(56000, False)
    assert read("Ok, deal!", at_least=15000, our_last=47000) == Reply(None, True)
    assert read("No deal, $500 minimum.", at_least=15000, our_last=47000) == Reply(50000, False)
    assert read("45k works for me", at_least=1000000, our_last=4500000) == Reply(4500000, True)


def test_in_a_chat_link_your_agent_sends_by_itself():
    deal = Deal(channel="chat")
    opening = deal.of("turn")[-1]
    assert opening["speaker"] == "you" and opening["price"] <= 52000
    deal.reply("I can do $560.")
    theirs, mine = deal.of("turn")[-2:]
    assert (theirs["speaker"], mine["speaker"]) == ("them", "you") and mine["price"] <= 52000


def test_a_chat_deal_waits_for_your_ok():
    deal = Deal(channel="chat")
    deal.reply("Ok, deal!")
    assert deal.state["status"] == "awaiting_approval" and deal.state["deal_price"] <= 52000
    assert "confirm" in deal.of("turn")[-1]["text"]
    state = deal.run(Command(resume={"action": "agree", "price": deal.state["deal_price"]}))
    assert state["status"] == "agreed"


def test_a_seller_in_a_chat_opens_with_the_asking_price():
    deal = Deal(side="sell", channel="chat", limit=52000)
    assert deal.of("turn")[-1]["price"] == 60000 and deal.waiting


def test_a_yes_to_a_price_past_your_limit_is_never_confirmed():
    deal = Deal()
    deal.reply("Deal!", sent="Honestly I could even do $900.")
    assert deal.draft["price"] is None or deal.draft["price"] <= 52000
