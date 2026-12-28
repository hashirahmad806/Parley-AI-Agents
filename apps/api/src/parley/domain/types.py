"""The data the whole app passes around. Money is whole cents."""

from dataclasses import dataclass
from typing import Literal, NotRequired, TypedDict

Side = Literal["buy", "sell"]
Speaker = Literal["you", "them"]
Style = Literal["tough", "steady", "friendly", "eager"]
Status = Literal["negotiating", "awaiting_approval", "agreed", "no_deal"]


class Turn(TypedDict):
    speaker: Speaker
    action: Literal["listing", "offer", "accept", "walk"]
    price: int | None
    text: str


class Mandate(TypedDict):
    side: Side
    limit: int
    style: Style
    target: NotRequired[int | None]


class Market(TypedDict):
    low: int
    high: int
    typical: int
    count: int


class Scenario(TypedDict):
    id: str
    title: str
    your_side: Side
    currency: str
    unit: str
    listing: int
    step: int
    comparables: list[int]
    default_limit: int
    their_limit: int
    their_style: Style
    sweetener: str


@dataclass(frozen=True)
class Draft:
    """A turn a brain proposes. It is shown only after the referee passes it."""

    action: Literal["offer", "accept"]
    price: int
    message: str
