"""The room graph's nodes. Each one receives only the state keys its input type lists."""

from typing import Any, Literal

from langgraph.config import get_stream_writer
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from parley.agents.contracts import Brains, TurnContext
from parley.domain.rules import accept_line, money
from parley.domain.scenarios import SCENARIOS
from parley.domain.score import score
from parley.domain.strategy import MAX_ROUNDS, buyer_opening, can_accept, price_range, within_limit
from parley.domain.types import Draft, Mandate, Market, Speaker, Turn
from parley.graph.state import Public, RoomState, TheirView, YourView

OTHER: dict[Speaker, Speaker] = {"you": "them", "them": "you"}
TurnGraph = CompiledStateGraph[Any, Any, Any, Any]


def _emit(kind: str, **data: Any) -> None:
    """The only way anything leaves the graph: explicit, public events."""
    get_stream_writer()({"type": kind, **data})


def scout_node(brains: Brains):  # no return type: LangGraph needs the parameter name "state"
    def scout(state: Public) -> dict[str, Any]:
        scenario = SCENARIOS[state["scenario_id"]]
        _emit("status", agent="scout", text="Searching listings…")
        market = brains.scout.research(scenario)
        _emit("research", **market)
        seller: Speaker = "them" if scenario["your_side"] == "buy" else "you"
        price = scenario["listing"]
        text = f"Asking {money(price, scenario['currency'])}{scenario['unit']}."
        listing = Turn(speaker=seller, action="listing", price=price, text=text)
        _emit("turn", index=0, **listing)
        return {
            "market": market,
            "turns": [listing],
            "status": "negotiating",
            "deal_price": None,
            "next_speaker": OTHER[seller],
        }

    return scout


def _context(state: Public, speaker: Speaker, mandate: Mandate, market: Market | None) -> TurnContext:
    """Set this turn's price range in code. The limit stays here and never reaches a brain."""
    scenario = SCENARIOS[state["scenario_id"]]
    priced = [(t["speaker"], t["price"]) for t in state["turns"] if t["price"] is not None]
    standing = next(price for who, price in reversed(priced) if who == OTHER[speaker])
    mine = [price for who, price in priced if who == speaker]
    round_no = 1 + sum(t["speaker"] == speaker and t["action"] != "listing" for t in state["turns"])
    side = mandate["side"]
    if side == "sell":
        opening = scenario["listing"]
    else:
        anchor = market["low"] if market else scenario["listing"] * 4 // 5
        opening = buyer_opening(mandate["limit"], anchor, scenario["step"], mandate.get("target"))
    low, high = price_range(
        side,
        opening,
        mandate["limit"],
        min(round_no, MAX_ROUNDS),
        mandate["style"],
        scenario["step"],
        mine[-1] if mine else None,
    )
    return TurnContext(
        speaker=speaker,
        side=side,
        item=scenario["title"],
        currency=scenario["currency"],
        listing=scenario["listing"],
        sweetener=scenario["sweetener"],
        standing=standing,
        low=low,
        high=high,
        can_accept=can_accept(side, standing, low, high),
        round_no=round_no,
        history=tuple(state["turns"]),
        market=market,
    )


def _as_turn(ctx: TurnContext, draft: Draft) -> Turn:
    """An offer that meets the other side's price is an accept of that price."""
    crosses = draft.price >= ctx.standing if ctx.side == "buy" else draft.price <= ctx.standing
    if draft.action == "accept" or crosses:
        text = (
            draft.message
            if draft.action == "accept"
            else accept_line(ctx.speaker, money(ctx.standing, ctx.currency))
        )
        return Turn(speaker=ctx.speaker, action="accept", price=ctx.standing, text=text)
    return Turn(speaker=ctx.speaker, action="offer", price=draft.price, text=draft.message)


def _play(state: Public, ctx: TurnContext, turn_graph: TurnGraph) -> dict[str, Any]:
    index = len(state["turns"])
    if ctx.round_no > MAX_ROUNDS and not ctx.can_accept:
        walk = Turn(speaker=ctx.speaker, action="walk", price=None, text="I'll have to pass. Good luck.")
        _emit("turn", index=index, **walk)
        return {"turns": [walk], "status": "no_deal"}
    _emit("status", agent="negotiator" if ctx.speaker == "you" else "opponent", text="Writing…")
    result = turn_graph.invoke({"ctx": ctx, "blocked": []})
    for reason in result["blocked"]:
        _emit("referee", speaker=ctx.speaker, reason=reason)
    turn = _as_turn(ctx, result["draft"])
    _emit("turn", index=index, **turn)  # only referee-approved messages reach anyone
    accepted = turn["action"] == "accept"
    return {
        "turns": [turn],
        "blocked": len(result["blocked"]),
        "next_speaker": OTHER[ctx.speaker],
        "status": "awaiting_approval" if accepted else "negotiating",
        "deal_price": turn["price"] if accepted else None,
    }


def you_turn_node(turn_graph: TurnGraph):
    def you_turn(state: YourView) -> dict[str, Any]:
        return _play(state, _context(state, "you", state["mandate"], state["market"]), turn_graph)

    return you_turn


def them_turn_node(turn_graph: TurnGraph):
    def them_turn(state: TheirView) -> dict[str, Any]:
        return _play(state, _context(state, "them", state["their_mandate"], None), turn_graph)

    return them_turn


def approval(state: YourView) -> Command[Literal["close", "them_turn"]]:
    """Pause for you. Nothing with side effects runs before interrupt(): this node restarts on resume."""
    decision: dict[str, Any] = interrupt({"price": state["deal_price"]})
    match decision["action"]:
        case "approve":
            return Command(update={"status": "agreed"}, goto="close")
        case "counter":
            price, mandate = int(decision["price"]), state["mandate"]
            if not within_limit(mandate["side"], price, mandate["limit"]):
                raise ValueError("A counter offer cannot go past your limit.")
            currency = SCENARIOS[state["scenario_id"]]["currency"]
            turn = Turn(
                speaker="you", action="offer", price=price, text=f"I can do {money(price, currency)}."
            )
            _emit("turn", index=len(state["turns"]), **turn)
            update = {"turns": [turn], "status": "negotiating", "deal_price": None, "next_speaker": "them"}
            return Command(update=update, goto="them_turn")
        case _:
            return Command(update={"status": "no_deal", "deal_price": None}, goto="close")


def scorecard(state: RoomState | dict[str, Any]) -> dict[str, Any]:
    """The reveal: score the result against the other side's secret limit."""
    mandate, status = state["mandate"], state["status"]
    yours: list[Turn] = [t for t in state["turns"] if t["speaker"] == "you" and t["action"] != "listing"]
    result = score(
        mandate["side"],
        mandate["limit"],
        state["their_mandate"]["limit"],
        state["deal_price"] if status == "agreed" else None,
        rounds=len(yours),
    )
    broke = any(
        t["price"] is not None and not within_limit(mandate["side"], t["price"], mandate["limit"])
        for t in yours
    )
    result["limit_break"] = broke or result["limit_break"]
    return {"status": status, "blocked": state.get("blocked", 0), **result}


def close(state: RoomState) -> dict[str, Any]:
    _emit("scorecard", **scorecard(state))
    return {}
