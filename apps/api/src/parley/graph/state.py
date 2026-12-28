"""What a room remembers, split by who may read it."""

from operator import add
from typing import Annotated, Any, TypedDict

from parley.domain.scenarios import SCENARIOS
from parley.domain.types import Item, Mandate, Market, Speaker, Status, Style, Turn


class Public(TypedDict):
    scenario_id: str
    item: Item
    turns: Annotated[list[Turn], add]
    status: Status
    deal_price: int | None
    next_speaker: Speaker


class YourView(Public):
    mandate: Mandate
    market: Market | None  # None when there are no prices to research


class TheirView(Public):
    their_mandate: Mandate


class RoomState(YourView, TheirView):
    blocked: Annotated[int, add]


def negotiation_input(
    scenario_id: str,
    item: Item,
    *,
    limit: int,
    style: Style,
    their_limit: int,
    their_style: Style,
    target: int | None = None,
) -> dict[str, Any]:
    """The starting state: the public item, your private mandate and the other side's secret one."""
    yours = item["your_side"]
    return {
        "scenario_id": scenario_id,
        "item": item,
        "mandate": Mandate(side=yours, limit=limit, style=style, target=target),
        "their_mandate": Mandate(
            side="sell" if yours == "buy" else "buy", limit=their_limit, style=their_style
        ),
    }


def room_input(scenario_id: str, limit: int, style: Style, target: int | None = None) -> dict[str, Any]:
    """A demo scenario's starting state."""
    scenario = SCENARIOS[scenario_id]
    item = Item(**{key: scenario[key] for key in Item.__required_keys__})  # type: ignore[typeddict-item]
    return negotiation_input(
        scenario_id,
        item,
        limit=limit,
        style=style,
        target=target,
        their_limit=scenario["their_limit"],
        their_style=scenario["their_style"],
    )
