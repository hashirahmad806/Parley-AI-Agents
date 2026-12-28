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


class Item(TypedDict):
    """What is being negotiated. Both sides may know all of it."""

    your_side: Side
    title: str
    currency: str
    unit: str
    listing: int
    step: int
    comparables: list[int]
    sweetener: str
    facts: NotRequired[str]  # your own listing text; the demo scenarios have none


class Scenario(Item):
    id: str
    default_limit: int
    their_limit: int  # secret until the reveal
    their_style: Style


@dataclass(frozen=True)
class Reply:
    """What the other side's message says."""

    price: int | None  # the price it proposes, if any
    accepts: bool  # it agrees to your last price


@dataclass(frozen=True)
class Draft:
    """A turn a brain proposes. It is shown only after the referee passes it."""

    action: Literal["offer", "accept"]
    price: int
    message: str
