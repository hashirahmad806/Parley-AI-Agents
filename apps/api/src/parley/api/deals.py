"""The co-pilot's endpoints: yours (opened with your key) and the chat link's (nothing private)."""

import hashlib
import secrets
from collections.abc import AsyncIterable, AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.sse import EventSourceResponse
from langgraph.types import Command

from parley.api.events import (
    Answer,
    ChatMessage,
    ChatView,
    DealEvent,
    DealView,
    DoneEvent,
    DraftEvent,
    EndEvent,
    ErrorEvent,
    GuestMessage,
    NewDeal,
    NewDealView,
    ResearchEvent,
    TurnEvent,
    deal_event,
)
from parley.api.rooms import Threads, Values, to_the_end
from parley.copilot.graph import Setup, deal_input
from parley.domain.strategy import within_limit
from parley.graph.turn import out_of_quota


def history(values: Values, waiting: bool, finished: bool) -> list[DealEvent]:
    """The deal so far, rebuilt from state (for page reloads)."""
    events: list[DealEvent] = []
    if market := values.get("market"):
        events.append(ResearchEvent(type="research", **market))
    events += [TurnEvent(type="turn", index=i, **turn) for i, turn in enumerate(values.get("turns", []))]
    if waiting and values["setup"]["channel"] == "paste":  # a chat link has already sent it
        events.append(DraftEvent(type="draft", **values["draft"]))
    if finished:
        rounds = sum(t["speaker"] == "you" and t["action"] != "listing" for t in values["turns"])
        price = values["deal_price"] if values["status"] == "agreed" else None
        saved = None
        if price is not None:
            setup = values["setup"]
            saved = setup["asking"] - price if setup["side"] == "buy" else price - setup["limit"]
        events.append(
            DoneEvent(type="done", status=values["status"], price=price, saved=saved, rounds=rounds)
        )
    return events


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class Deals(Threads):
    async def create(self, new: NewDeal) -> tuple[str, str]:
        key = secrets.token_urlsafe(24)
        start = deal_input(Setup(**new.model_dump())) | {"owner": _hash(key)}
        return await self.open(start), key

    async def view(self, deal_id: str) -> DealView:
        values, next_nodes = await self.snapshot(deal_id)
        status = values["status"]
        finished = not next_nodes and status in {"agreed", "no_deal"}
        return DealView(
            deal_id=deal_id,
            setup=NewDeal.model_validate(values["setup"]),
            status=status,
            price=values["deal_price"] if status in {"agreed", "awaiting_approval"} else None,
            events=history(values, next_nodes == ("answer",), finished),
        )

    async def chat(self, deal_id: str) -> ChatView:
        """The chat link's view. It carries only what was said, never your limit or notes."""
        values, next_nodes = await self.snapshot(deal_id)
        setup, status = values["setup"], values["status"]
        if status == "agreed":
            state = "agreed"
        elif not next_nodes:
            state = "closed"
        else:
            state = "waiting_for_approval" if status == "awaiting_approval" else "open"
        return ChatView(
            title=setup["title"],
            listing_text=setup["listing_text"],
            currency=setup["currency"],
            asking=setup["asking"],
            your_role="seller" if setup["side"] == "buy" else "buyer",
            messages=[
                ChatMessage(sender="you" if t["speaker"] == "them" else "agent", text=t["text"])
                for t in values.get("turns", [])
                if t["action"] != "listing"
            ],
            status=state,
            price=values["deal_price"] if state == "agreed" else None,
        )

    async def stream(self, deal_id: str, payload: Any) -> AsyncIterator[DealEvent]:
        config = self.config(deal_id)
        async for chunk in self.graph.astream(payload, config, stream_mode="custom", version="v2"):
            yield deal_event.validate_python(chunk["data"])


router = APIRouter(prefix="/api/deals")


def get_deals(request: Request) -> Deals:
    return request.app.state.deals


DealsDep = Annotated[Deals, Depends(get_deals)]


async def owned_deal(deal_id: str, deals: DealsDep, x_deal_key: Annotated[str, Header()] = "") -> str:
    """Your deal, opened with your key. A wrong key looks the same as no deal."""
    values, _ = await deals.snapshot(deal_id)
    if not values or not secrets.compare_digest(values.get("owner", ""), _hash(x_deal_key)):
        raise HTTPException(404, "No such deal.")
    return deal_id


Owned = Annotated[str, Depends(owned_deal)]


async def claimed_deal(deal_id: Owned, deals: DealsDep) -> AsyncIterator[str]:
    """One run per deal at a time."""
    if deal_id in deals.busy:
        raise HTTPException(409, "This deal is already being written.")
    deals.busy.add(deal_id)
    try:
        yield deal_id
    finally:
        deals.busy.discard(deal_id)


Claimed = Annotated[str, Depends(claimed_deal)]


@router.post("", status_code=201)
async def create_deal(new: NewDeal, deals: DealsDep) -> NewDealView:
    deal_id, key = await deals.create(new)
    return NewDealView(**(await deals.view(deal_id)).model_dump(), key=key)


@router.get("/{deal_id}")
async def get_deal(deal_id: Owned, deals: DealsDep) -> DealView:
    return await deals.view(deal_id)


@router.post("/{deal_id}/run", response_class=EventSourceResponse)
async def run_deal(deal_id: Claimed, deals: DealsDep) -> AsyncIterable[DealEvent | ErrorEvent | EndEvent]:
    async for event in to_the_end(deals.stream(deal_id, None)):
        yield event


async def answer_payload(answer: Answer, deal_id: Claimed, deals: DealsDep) -> Command[Any]:
    values, next_nodes = await deals.snapshot(deal_id)
    if next_nodes != ("answer",):
        raise HTTPException(409, "There is no draft waiting for your answer.")
    setup = values["setup"]
    if answer.action == "agree" and not within_limit(setup["side"], answer.price or 0, setup["limit"]):
        raise HTTPException(422, "You cannot agree to a price past your limit.")
    return Command(resume=answer.model_dump())


@router.post("/{deal_id}/answer", response_class=EventSourceResponse)
async def answer_deal(
    deal_id: Claimed, payload: Annotated[Any, Depends(answer_payload)], deals: DealsDep
) -> AsyncIterable[DealEvent | ErrorEvent | EndEvent]:
    async for event in to_the_end(deals.stream(deal_id, payload)):
        yield event


chat_router = APIRouter(prefix="/api/chat")


async def chat_deal(deal_id: str, deals: DealsDep) -> str:
    values, _ = await deals.snapshot(deal_id)
    if not values or values["setup"].get("channel") != "chat":
        raise HTTPException(404, "This chat link does not work.")
    return deal_id


ChatDeal = Annotated[str, Depends(chat_deal)]


@chat_router.get("/{deal_id}")
async def get_chat(deal_id: ChatDeal, deals: DealsDep) -> ChatView:
    return await deals.chat(deal_id)


@chat_router.post("/{deal_id}")
async def guest_says(deal_id: ChatDeal, guest: GuestMessage, deals: DealsDep) -> ChatView:
    """Their message goes to your agent, which answers by itself."""
    if deal_id in deals.busy:
        raise HTTPException(409, "The agent is still writing.")
    deals.busy.add(deal_id)
    try:
        values, next_nodes = await deals.snapshot(deal_id)
        if next_nodes not in ((), ("answer",)):  # a reply was never written: write it first
            await deals.graph.ainvoke(None, deals.config(deal_id))
            if values["turns"] and values["turns"][-1]["text"] == guest.message:  # sent again to retry
                return await deals.chat(deal_id)
            values, next_nodes = await deals.snapshot(deal_id)
        if values["status"] == "awaiting_approval":
            raise HTTPException(409, "Waiting for their approval.")
        if next_nodes != ("answer",):
            raise HTTPException(409, "This negotiation has ended.")
        reply = Command(resume={"action": "reply", "reply": guest.message})
        await deals.graph.ainvoke(reply, deals.config(deal_id))
    except Exception as error:
        if not out_of_quota(error):
            raise
        raise HTTPException(503, "The agent cannot reply right now. Please try again later.") from error
    finally:
        deals.busy.discard(deal_id)
    return await deals.chat(deal_id)
