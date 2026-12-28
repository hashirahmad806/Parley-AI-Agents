"""Everything the browser may know. The web app's TypeScript types are generated from these."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter

from parley.domain.types import Side, Speaker, Status, Style


class StatusEvent(BaseModel):
    type: Literal["status"]
    agent: Literal["scout", "negotiator", "opponent"]
    text: str


class ResearchEvent(BaseModel):
    type: Literal["research"]
    low: int
    high: int
    typical: int
    count: int


class TurnEvent(BaseModel):
    type: Literal["turn"]
    index: int
    speaker: Speaker
    action: Literal["listing", "offer", "accept", "walk"]
    price: int | None
    text: str


class RefereeEvent(BaseModel):
    type: Literal["referee"]
    speaker: Speaker
    reason: str


class ApprovalEvent(BaseModel):
    type: Literal["approval_required"]
    price: int


class ScorecardEvent(BaseModel):
    type: Literal["scorecard"]
    status: Status
    deal_price: int | None
    share: int | None
    rounds: int
    blocked: int
    their_limit: int  # revealed only now
    limit_break: bool


RoomEvent = Annotated[
    StatusEvent | ResearchEvent | TurnEvent | RefereeEvent | ApprovalEvent | ScorecardEvent,
    Field(discriminator="type"),
]
room_event: TypeAdapter[RoomEvent] = TypeAdapter(RoomEvent)


class ScenarioView(BaseModel):
    """A scenario without the other side's secrets."""

    id: str
    title: str
    your_side: Side
    currency: str
    unit: str
    listing: int
    step: int
    default_limit: int


class RoomView(BaseModel):
    room_id: str
    scenario: ScenarioView
    limit: int
    style: Style
    status: Status
    events: list[RoomEvent]


class NewRoom(BaseModel):
    scenario_id: str
    limit: int = Field(gt=0)
    style: Style = "friendly"
    target: int | None = Field(default=None, gt=0)


class Decision(BaseModel):
    action: Literal["approve", "walk", "counter"]
    price: int | None = Field(default=None, gt=0)


class Rewind(BaseModel):
    keep_turns: int = Field(ge=1)
    style: Style
