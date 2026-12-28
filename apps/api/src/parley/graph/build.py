"""Wire the room: scout, turns back and forth, your approval, the scorecard."""

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from parley.agents.contracts import Brains
from parley.graph.nodes import approval, close, scout_node, them_turn_node, you_turn_node
from parley.graph.state import Public, RoomState
from parley.graph.turn import RETRY, build_turn_graph


def route(state: Public) -> str:
    if state["status"] == "awaiting_approval":
        return "approval"
    if state["status"] == "no_deal":
        return "close"
    return f"{state['next_speaker']}_turn"


def build_graph(
    brains: Brains, checkpointer: BaseCheckpointSaver[Any]
) -> CompiledStateGraph[Any, Any, Any, Any]:
    turn_graph = build_turn_graph(brains)
    graph = StateGraph(RoomState)
    graph.add_node("scout", scout_node(brains), retry_policy=RETRY)
    graph.add_node("you_turn", you_turn_node(turn_graph))
    graph.add_node("them_turn", them_turn_node(turn_graph))
    graph.add_node("approval", approval)
    graph.add_node("close", close)
    graph.add_edge(START, "scout")
    for node in ("scout", "you_turn", "them_turn"):
        graph.add_conditional_edges(node, route, ["you_turn", "them_turn", "approval", "close"])
    graph.add_edge("close", END)
    return graph.compile(checkpointer=checkpointer)
