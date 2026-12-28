"""The co-pilot graph: draft your next message, wait while you send it, read their reply.

The same turn graph writes and checks every draft, and code sets every price range,
so a draft never goes past your limit. Nothing is ever sent for you."""

from operator import add
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from parley.agents.contracts import Brains, Reader, TurnContext
from parley.agents.scout import summarize
from parley.domain.rules import money, price_amounts
from parley.domain.strategy import (
    MAX_ROUNDS,
    buyer_opening,
    can_accept,
    price_range,
    price_step,
    within_limit,
)
from parley.domain.types import Draft, Market, Side, Status, Style, Turn
from parley.graph.turn import RETRY, build_turn_graph


class Setup(TypedDict):
    side: Side
    title: str
    listing_text: str
    currency: str
    asking: int  # money is whole cents
    limit: int  # private: only code reads it
    style: Style
    comparables: list[int]
    first_message: str  # what they wrote before you asked for help, if anything
    channel: Literal["paste", "chat"]  # "chat": they type in your link and drafts are sent by themselves


class Suggestion(TypedDict):
    action: Literal["offer", "accept", "walk"]
    price: int | None
    text: str
    why: str


class DealState(TypedDict):
    setup: Setup
    market: Market | None
    turns: Annotated[list[Turn], add]
    draft: Suggestion
    accepted: bool  # they said yes to your last price
    status: Status
    deal_price: int | None
    owner: str  # a hash of your key, so nobody else can read this deal


def deal_input(setup: Setup) -> dict[str, Any]:
    return {"setup": setup, "turns": [], "accepted": False, "status": "negotiating", "deal_price": None}


def _emit(kind: str, **data: Any) -> None:
    get_stream_writer()({"type": kind, **data})


def _emit_turns(start: int, turns: list[Turn]) -> None:
    for index, turn in enumerate(turns, start):
        _emit("turn", index=index, **turn)


def _their_turn(
    setup: Setup, message: str, reader: Reader, our_last: int | None, their_price: int | None = None
) -> tuple[Turn, bool]:
    """Their reply as a turn. A price counts only if their message (or you) actually names it."""
    at_least = setup["asking"] // 4
    reply = reader.read(message, at_least=at_least, our_last=our_last, currency=setup["currency"])
    named = reply.price if reply.price in price_amounts(message, at_least) else None
    price = their_price or named
    if reply.accepts and our_last is not None and price in (None, our_last):
        return Turn(speaker="them", action="accept", price=our_last, text=message), True
    return Turn(speaker="them", action="offer", price=price, text=message), False


def _context(state: DealState) -> TurnContext:
    """This round's price range, set by code. The limit stays here and never reaches a model."""
    setup, turns = state["setup"], state["turns"]
    side, asking, limit = setup["side"], setup["asking"], setup["limit"]
    theirs = [t["price"] for t in turns if t["speaker"] == "them" and t["price"] is not None]
    yours = [t for t in turns if t["speaker"] == "you" and t["action"] != "listing"]
    # A message you changed past your limit never widens the range.
    offered = [t["price"] for t in yours if t["price"] is not None and within_limit(side, t["price"], limit)]
    market, step = state["market"], price_step(asking)
    anchor = market["low"] if market else asking * 4 // 5
    opening = asking if side == "sell" else buyer_opening(limit, anchor, step)
    round_no = len(yours) + 1
    low, high = price_range(
        side,
        opening,
        limit,
        min(round_no, MAX_ROUNDS),
        setup["style"],
        step,
        offered[-1] if offered else None,
    )
    low, high = (min(low, limit), min(high, limit)) if side == "buy" else (max(low, limit), max(high, limit))
    standing = theirs[-1] if theirs else asking
    return TurnContext(
        speaker="you",
        side=side,
        item=setup["title"],
        currency=setup["currency"],
        listing=asking,
        sweetener="",
        standing=standing,
        low=low,
        high=high,
        can_accept=bool(theirs) and can_accept(side, standing, low, high),
        round_no=round_no,
        history=tuple(turns),
        market=market,
        facts=f"{setup['title']}. {setup['listing_text']}".strip(),
        ghost=True,
        they_priced=bool(theirs),
    )


def _suggestion(ctx: TurnContext, draft: Draft, confirm: bool) -> Suggestion:
    """A checked draft, with the reason for its price. A draft sent by itself never commits you."""

    def say(cents: int) -> str:
        return money(cents, ctx.currency)

    crosses = ctx.they_priced and (
        draft.price >= ctx.standing if ctx.side == "buy" else draft.price <= ctx.standing
    )
    if draft.action == "accept" or crosses:
        text = draft.message if draft.action == "accept" else f"{say(ctx.standing)} works for me."
        if confirm:
            text = f"{say(ctx.standing)} works. Let me just confirm it."
        why = f"Their {say(ctx.standing)} is within your range this round, so this accepts it."
        return Suggestion(action="accept", price=ctx.standing, text=text, why=why)
    theirs = f"Their price is {say(ctx.standing)}." if ctx.they_priced else "They have not named a price yet."
    why = f"Round {ctx.round_no} of {MAX_ROUNDS}: this round goes from {say(ctx.low)} to {say(ctx.high)}. "
    return Suggestion(action="offer", price=draft.price, text=draft.message, why=why + theirs)


def after_draft(state: DealState) -> str:
    return "close" if state["status"] == "no_deal" else "answer"


def build_copilot_graph(
    brains: Brains, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[Any, Any, Any, Any]:
    turn_graph = build_turn_graph(brains)

    def begin(state: DealState) -> dict[str, Any]:
        setup = state["setup"]
        asking, currency = setup["asking"], setup["currency"]
        comparables = setup["comparables"]
        market = summarize(comparables, price_step(asking)) if comparables else None
        if market:
            _emit("research", **market)
        seller = "them" if setup["side"] == "buy" else "you"
        listing = f"Asking {money(asking, currency)}."
        turns = [Turn(speaker=seller, action="listing", price=asking, text=listing)]
        if setup["first_message"]:
            turns.append(_their_turn(setup, setup["first_message"], brains.reader, our_last=None)[0])
        _emit_turns(0, turns)
        return {"market": market, "turns": turns}

    def draft(state: DealState) -> dict[str, Any]:
        setup, turns = state["setup"], state["turns"]
        chat = setup["channel"] == "chat"
        ctx = _context(state)

        def say(cents: int) -> str:
            return money(cents, ctx.currency)

        heard = any(t["speaker"] == "them" and t["action"] != "listing" for t in turns)
        if state["accepted"]:  # they agreed to your price: confirm it
            price = turns[-1]["price"]
            assert price is not None
            after = "Let me just confirm it." if chat else "How shall we arrange it?"
            suggestion = Suggestion(
                action="accept",
                price=price,
                text=f"Great, {say(price)} it is. {after}",
                why="They accepted your price. Send this, then press We agreed.",
            )
        elif chat and setup["side"] == "sell" and not heard:  # no concession before they speak
            text = f"Hi! The {setup['title']} is {say(setup['asking'])}. Happy to answer questions."
            why = "The buyer has not written yet, so this opens at your asking price."
            suggestion = Suggestion(action="offer", price=setup["asking"], text=text, why=why)
        elif ctx.round_no > MAX_ROUNDS and not ctx.can_accept:
            suggestion = Suggestion(
                action="walk",
                price=None,
                text="I'll have to pass. Good luck.",
                why=f"{MAX_ROUNDS} rounds without a price within your limit. Walking away is fine.",
            )
        else:
            _emit("status", agent="negotiator", text="Writing…")
            result = turn_graph.invoke({"ctx": ctx, "blocked": []})
            for reason in result["blocked"]:
                _emit("referee", speaker="you", reason=reason)
            suggestion = _suggestion(ctx, result["draft"], confirm=chat)
        _emit("draft", **suggestion)
        if not chat:
            return {"draft": suggestion}
        # A chat link sends the draft by itself; agreeing still waits for your OK.
        sent = Turn(
            speaker="you", action=suggestion["action"], price=suggestion["price"], text=suggestion["text"]
        )
        _emit_turns(len(turns), [sent])
        update: dict[str, Any] = {"draft": suggestion, "turns": [sent]}
        if suggestion["action"] == "accept":
            update |= {"status": "awaiting_approval", "deal_price": suggestion["price"]}
        elif suggestion["action"] == "walk":
            update["status"] = "no_deal"
        return update

    def answer(state: DealState) -> Command[Literal["draft", "close"]]:
        """Wait for you. Nothing runs before interrupt(): this node restarts when you answer."""
        decision: dict[str, Any] = interrupt(state["draft"])
        setup, suggestion = state["setup"], state["draft"]
        side, limit, currency = setup["side"], setup["limit"], setup["currency"]
        if decision["action"] == "walk":
            return Command(update={"status": "no_deal"}, goto="close")
        if decision["action"] == "agree":
            price = int(decision["price"])
            if not within_limit(side, price, limit):
                raise ValueError("You cannot agree to a price past your limit.")
            return Command(update={"status": "agreed", "deal_price": price}, goto="close")
        if setup["channel"] == "chat":  # your draft is already sent; only their message is new
            if state["status"] == "awaiting_approval":
                raise ValueError("This deal is waiting for your approval.")
            theirs, accepted = _their_turn(setup, decision["reply"], brains.reader, suggestion["price"])
            _emit_turns(len(state["turns"]), [theirs])
            return Command(update={"turns": [theirs], "accepted": accepted}, goto="draft")
        sent = decision.get("sent") or suggestion["text"]
        public = {setup["asking"], *(t["price"] for t in state["turns"] if t["speaker"] == "them")}
        named = [p for p in price_amounts(sent, setup["asking"] // 4) if p not in public]
        price = named[-1] if named else suggestion["price"]
        if price is not None and not within_limit(side, price, limit):
            text = (
                f"Your message names {money(price, currency)}, past your limit of {money(limit, currency)}."
            )
            _emit("warning", text=text)
        yours = Turn(speaker="you", action=suggestion["action"], price=price, text=sent)
        theirs, accepted = _their_turn(
            setup, decision["reply"], brains.reader, price, decision.get("their_price")
        )
        _emit_turns(len(state["turns"]), [yours, theirs])
        if accepted and price is not None and not within_limit(side, price, limit):
            accepted = False  # their yes is to a price past your limit: Parley will not confirm it
            _emit("warning", text="They agreed to a price past your limit, so Parley will not confirm it.")
        return Command(update={"turns": [yours, theirs], "accepted": accepted}, goto="draft")

    def close(state: DealState) -> dict[str, Any]:
        setup = state["setup"]
        price = state["deal_price"] if state["status"] == "agreed" else None
        saved = None
        if price is not None:  # what you kept: below their asking price, or above your floor
            saved = setup["asking"] - price if setup["side"] == "buy" else price - setup["limit"]
        rounds = sum(t["speaker"] == "you" and t["action"] != "listing" for t in state["turns"])
        _emit("done", status=state["status"], price=price, saved=saved, rounds=rounds)
        return {}

    graph = StateGraph(DealState)
    graph.add_node("begin", begin, retry_policy=RETRY)
    graph.add_node("draft", draft, retry_policy=RETRY)
    graph.add_node("answer", answer, retry_policy=RETRY)
    graph.add_node("close", close)
    graph.add_edge(START, "begin")
    graph.add_edge("begin", "draft")
    graph.add_conditional_edges("draft", after_draft, ["answer", "close"])
    graph.add_edge("close", END)
    return graph.compile(checkpointer=checkpointer)
