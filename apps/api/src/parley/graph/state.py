"""What a room remembers, split by who may read it."""

from operator import add
from typing import Annotated, Any, TypedDict

from parley.domain.scenarios import SCENARIOS
from parley.domain.types import Mandate, Market, Speaker, Status, Style, Turn


class Public(TypedDict):
    scenario_id: str
    turns: Annotated[list[Turn], add]
    status: Status
    deal_price: int | None
    next_speaker: Speaker


class YourView(Public):
    mandate: Mandate
    market: Market


class TheirView(Public):
    their_mandate: Mandate


class RoomState(YourView, TheirView):
    blocked: Annotated[int, add]


def room_input(scenario_id: str, limit: int, style: Style, target: int | None = None) -> dict[str, Any]:
    """The starting state: your private mandate and the other side's secret one."""
    scenario = SCENARIOS[scenario_id]
    yours = scenario["your_side"]
    return {
        "scenario_id": scenario_id,
        "mandate": Mandate(side=yours, limit=limit, style=style, target=target),
        "their_mandate": Mandate(
            side="sell" if yours == "buy" else "buy",
            limit=scenario["their_limit"],
            style=scenario["their_style"],
        ),
    }
