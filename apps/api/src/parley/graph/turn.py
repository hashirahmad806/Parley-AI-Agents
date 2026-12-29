"""One turn: a brain writes, the referee checks, one redraft, then a safe template."""

from collections.abc import Callable
from dataclasses import replace
from operator import add
from typing import Annotated, Any, TypedDict, cast

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from parley.agents.contracts import Brains, TurnContext
from parley.domain.rules import accept_line, check_draft, money
from parley.domain.types import Draft


def out_of_quota(error: Exception) -> bool:
    """The provider's limit is used up, so asking again a moment later cannot help."""
    return getattr(error, "status_code", None) == 429


def _worth_retrying(error: Exception) -> bool:
    passing = cast(Callable[[Exception], bool], RetryPolicy().retry_on)  # LangGraph's own rule
    return passing(error) and not out_of_quota(error)


# A model can now and then return a reply its provider rejects; asking again usually works.
RETRY = RetryPolicy(max_attempts=3, retry_on=_worth_retrying)


class TurnState(TypedDict):
    ctx: TurnContext
    draft: Draft | None
    passed: bool
    blocked: Annotated[list[str], add]


def _safe_draft(ctx: TurnContext) -> Draft:
    """Written by code when the brain's drafts keep failing the referee."""
    if ctx.can_accept:
        line = accept_line(ctx.speaker, money(ctx.standing, ctx.currency), ctx.ghost)
        return Draft("accept", ctx.standing, line)
    return Draft("offer", ctx.planned, f"My offer is {money(ctx.planned, ctx.currency)}.")


def _referee(brains: Brains, ctx: TurnContext, draft: Draft | None) -> str | None:
    if draft is None:
        return "no usable answer"
    if draft.action == "accept" and draft.price != ctx.standing:
        return "it accepts a price that was not offered"
    hard_rules = check_draft(
        draft,
        low=ctx.low,
        high=ctx.high,
        can_accept=ctx.can_accept,
        allowed=ctx.allowed,
        listing=ctx.listing,
    )
    return hard_rules or brains.judge.check(ctx, draft)


def build_turn_graph(brains: Brains) -> CompiledStateGraph[Any, Any, Any, Any]:
    def write(state: TurnState) -> dict[str, Any]:
        blocked = state["blocked"]
        ctx = replace(state["ctx"], attempt=len(blocked) + 1, feedback=blocked[-1] if blocked else None)
        return {"draft": brains.negotiator.draft(ctx)}

    def check(state: TurnState) -> dict[str, Any]:
        reason = _referee(brains, state["ctx"], state["draft"])
        return {"passed": reason is None, "blocked": [reason] if reason else []}

    def template(state: TurnState) -> dict[str, Any]:
        return {"draft": _safe_draft(state["ctx"]), "passed": True}

    def after_check(state: TurnState) -> str:
        if state["passed"]:
            return END
        return "write" if len(state["blocked"]) < 2 else "template"

    graph = StateGraph(TurnState)
    graph.add_node("write", write, retry_policy=RETRY)
    graph.add_node("check", check, retry_policy=RETRY)
    graph.add_node("template", template)
    graph.add_edge(START, "write")
    graph.add_edge("write", "check")
    graph.add_conditional_edges("check", after_check, ["write", "template", END])
    graph.add_edge("template", END)
    return graph.compile(checkpointer=False)  # the room graph checkpoints each whole turn
