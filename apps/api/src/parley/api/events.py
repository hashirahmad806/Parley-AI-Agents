"""Everything the browser may know. The web app's TypeScript types are generated from these."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter, model_validator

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


class ErrorEvent(BaseModel):
    """A stream that stopped early, and why."""

    type: Literal["error"]
    text: str


class EndEvent(BaseModel):
    """The last event of a finished stream. A page that sees neither this nor an error was cut off."""

    type: Literal["end"]


class DraftEvent(BaseModel):
    """Your next message, written and checked. You send it yourself."""

    type: Literal["draft"]
    action: Literal["offer", "accept", "walk"]
    price: int | None
    text: str
    why: str


class WarningEvent(BaseModel):
    type: Literal["warning"]
    text: str


class DoneEvent(BaseModel):
    type: Literal["done"]
    status: Status
    price: int | None
    saved: int | None  # below their asking price when buying, above your floor when selling
    rounds: int


DealEvent = Annotated[
    StatusEvent | ResearchEvent | TurnEvent | RefereeEvent | DraftEvent | WarningEvent | DoneEvent,
    Field(discriminator="type"),
]
deal_event: TypeAdapter[DealEvent] = TypeAdapter(DealEvent)

Money = Annotated[int, Field(gt=0, le=10**12)]  # whole cents
Message = Annotated[str, Field(max_length=3000)]


class ItemForm(BaseModel):
    """What you fill in about your own item."""

    side: Side
    title: str = Field(min_length=1, max_length=100)
    listing_text: Message = ""
    currency: str = Field(default="$", min_length=1, max_length=4)
    asking: Money
    limit: Money
    style: Style = "friendly"
    comparables: list[Money] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def a_floor_below_the_price(self) -> "ItemForm":
        if self.side == "sell" and self.limit > self.asking:
            raise ValueError("Your lowest price cannot be above your asking price.")
        return self


class NewDeal(ItemForm):
    channel: Literal["paste", "chat"] = "paste"  # you paste their replies, or they type in a chat link
    first_message: Message = ""

    @model_validator(mode="after")
    def a_pasted_sale_needs_the_buyers_message(self) -> "NewDeal":
        if self.side == "sell" and self.channel == "paste" and not self.first_message.strip():
            raise ValueError("Paste the buyer's message first.")
        return self


class NewPractice(ItemForm):
    """Your own item with an AI on the other side."""

    their_limit: Money  # the AI's secret limit, for this test


class Answer(BaseModel):
    """What happened since the last draft."""

    action: Literal["reply", "agree", "walk"]
    reply: Message | None = None  # their message
    sent: Message | None = None  # yours, if you changed the draft
    their_price: Money | None = None  # if you want to state their price yourself
    price: Money | None = None  # the price you agreed

    @model_validator(mode="after")
    def complete(self) -> "Answer":
        if self.action == "reply" and not (self.reply or "").strip():
            raise ValueError("Paste their reply.")
        if self.action == "agree" and self.price is None:
            raise ValueError("Say which price you agreed.")
        return self


class DealView(BaseModel):
    deal_id: str
    setup: NewDeal
    status: Status
    price: int | None  # agreed, or waiting for your approval
    events: list[DealEvent]


class NewDealView(DealView):
    key: str  # only you get it; it opens the deal, including your limit


class ChatMessage(BaseModel):
    sender: Literal["you", "agent"]  # "you" is the person typing in the chat link
    text: str


class ChatView(BaseModel):
    """What the other side of a chat link may see: nothing private."""

    title: str
    listing_text: str
    currency: str
    asking: int
    your_role: Literal["buyer", "seller"]
    messages: list[ChatMessage]
    status: Literal["open", "waiting_for_approval", "agreed", "closed"]
    price: int | None  # once agreed


class GuestMessage(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
