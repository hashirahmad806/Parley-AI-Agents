"""The web API: rooms, live events, approval, rewind, and what it must never do."""

import json
import time
from dataclasses import replace
from typing import Any

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient

from parley.agents.contracts import TurnContext
from parley.api.app import create_app
from parley.api.events import RoomView
from parley.domain.types import Draft, Market, Scenario
from parley.llm.scripted import ScriptedNegotiator, ScriptedScout, scripted_brains
from parley.settings import Settings

LAPTOP = {"scenario_id": "laptop", "limit": 52000, "style": "friendly"}


def events(response: httpx.Response) -> list[dict[str, Any]]:
    """A stream's events. It has to say how it stopped: "end" (dropped here) or "error"."""
    assert response.status_code == 200, response.text
    seen = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert seen[-1]["type"] in ("end", "error"), "the stream was cut off"
    return seen[:-1] if seen[-1]["type"] == "end" else seen


@pytest.fixture
def client():
    with TestClient(create_app(brains=scripted_brains(), settings=Settings())) as test_client:
        yield test_client


def new_room(client: TestClient) -> str:
    response = client.post("/api/rooms", json=LAPTOP)
    assert response.status_code == 201, response.text
    return response.json()["room_id"]


def test_a_run_streams_until_it_needs_your_approval(client: TestClient):
    room = new_room(client)
    seen = events(client.post(f"/api/rooms/{room}/run"))
    assert seen[-1]["type"] == "approval_required"
    assert [e["type"] for e in seen[:3]] == ["status", "research", "turn"]
    assert all("their_limit" not in e for e in seen)
    assert "their_limit" not in client.get(f"/api/rooms/{room}").json()["scenario"]


def test_approving_reveals_the_scorecard(client: TestClient):
    room = new_room(client)
    events(client.post(f"/api/rooms/{room}/run"))
    seen = events(client.post(f"/api/rooms/{room}/decision", json={"action": "approve"}))
    assert seen[-1]["type"] == "scorecard" and seen[-1]["status"] == "agreed"
    view = client.get(f"/api/rooms/{room}").json()
    assert view["status"] == "agreed" and view["events"][-1]["type"] == "scorecard"


def test_a_counter_beyond_your_limit_is_refused(client: TestClient):
    room = new_room(client)
    events(client.post(f"/api/rooms/{room}/run"))
    response = client.post(f"/api/rooms/{room}/decision", json={"action": "counter", "price": 53000})
    assert response.status_code == 422
    assert client.get(f"/api/rooms/{room}").json()["status"] == "awaiting_approval"


def test_you_cannot_decide_before_there_is_a_deal(client: TestClient):
    room = new_room(client)
    assert client.post(f"/api/rooms/{room}/decision", json={"action": "approve"}).status_code == 409


def test_rewind_branches_from_an_earlier_turn(client: TestClient):
    room = new_room(client)
    events(client.post(f"/api/rooms/{room}/run"))
    view = client.post(f"/api/rooms/{room}/rewind", json={"keep_turns": 2, "style": "tough"}).json()
    assert [e["type"] for e in view["events"]].count("turn") == 2 and view["style"] == "tough"
    assert events(client.post(f"/api/rooms/{room}/run"))[-1]["type"] == "approval_required"


@pytest.mark.parametrize(
    "body",
    [
        LAPTOP | {"limit": 0},
        LAPTOP | {"scenario_id": "yacht"},
        {"scenario_id": "freelance", "limit": 6500, "style": "tough"},
    ],
    ids=["no limit", "unknown scenario", "floor above your asking price"],
)
def test_bad_rooms_are_refused(client: TestClient, body: dict[str, Any]):
    assert client.post("/api/rooms", json=body).status_code == 422


def test_an_unknown_room_is_not_found(client: TestClient):
    assert client.get("/api/rooms/nope").status_code == 404
    assert client.post("/api/rooms/nope/run").status_code == 404


def test_old_rooms_are_dropped_so_a_public_server_stays_small():
    app = create_app(brains=scripted_brains(), settings=Settings(max_rooms=2))
    with TestClient(app) as test_client:
        oldest, *_ = [new_room(test_client) for _ in range(3)]
        assert test_client.get(f"/api/rooms/{oldest}").status_code == 404


class SlowScout(ScriptedScout):
    def research(self, scenario: Scenario) -> Market:
        time.sleep(0.5)
        return super().research(scenario)


def test_a_second_run_on_a_busy_room_is_refused():
    app = create_app(brains=replace(scripted_brains(), scout=SlowScout()))
    statuses: list[int] = []

    async def scenario() -> None:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                room = (await client.post("/api/rooms", json=LAPTOP)).json()["room_id"]

                async def run(delay: float) -> None:
                    await anyio.sleep(delay)
                    statuses.append((await client.post(f"/api/rooms/{room}/run")).status_code)

                async with anyio.create_task_group() as tasks:
                    tasks.start_soon(run, 0)
                    tasks.start_soon(run, 0.2)

    anyio.run(scenario)
    assert sorted(statuses) == [200, 409]


DEAL = {
    "side": "buy",
    "title": "Used laptop",
    "listing_text": "16GB RAM, charger included.",
    "asking": 60000,
    "limit": 52000,
}


def new_deal(client: TestClient, **changes: Any) -> tuple[str, dict[str, str]]:
    response = client.post("/api/deals", json=DEAL | changes)
    assert response.status_code == 201, response.text
    body = response.json()
    return body["deal_id"], {"X-Deal-Key": body["key"]}


def answer(client: TestClient, deal: tuple[str, dict[str, str]], **body: Any) -> httpx.Response:
    return client.post(f"/api/deals/{deal[0]}/answer", json=body, headers=deal[1])


def run(client: TestClient, deal: tuple[str, dict[str, str]]) -> list[dict[str, Any]]:
    return events(client.post(f"/api/deals/{deal[0]}/run", headers=deal[1]))


def view(client: TestClient, deal: tuple[str, dict[str, str]]) -> dict[str, Any]:
    response = client.get(f"/api/deals/{deal[0]}", headers=deal[1])
    assert response.status_code == 200, response.text
    return response.json()


def say(client: TestClient, deal: tuple[str, dict[str, str]], message: str) -> httpx.Response:
    return client.post(f"/api/chat/{deal[0]}", json={"message": message})


def test_the_copilot_drafts_and_answers_their_reply(client: TestClient):
    deal = new_deal(client)
    first = run(client, deal)[-1]
    assert first["type"] == "draft" and first["price"] <= 52000
    assert events(answer(client, deal, action="reply", reply="I can do $540."))[-1]["type"] == "draft"
    now = view(client, deal)
    assert now["events"][-1]["type"] == "draft" and now["setup"]["limit"] == 52000


def test_the_copilot_refuses_to_agree_past_your_limit(client: TestClient):
    deal = new_deal(client)
    run(client, deal)
    assert answer(client, deal, action="agree", price=53000).status_code == 422
    assert answer(client, deal, action="reply").status_code == 422  # their message is missing
    assert events(answer(client, deal, action="walk"))[-1]["status"] == "no_deal"
    assert answer(client, deal, action="walk").status_code == 409


def test_a_seller_starts_from_the_buyers_message(client: TestClient):
    assert client.post("/api/deals", json=DEAL | {"side": "sell"}).status_code == 422


def test_only_the_owner_can_open_a_deal(client: TestClient):
    deal = new_deal(client, channel="chat")
    for headers in ({}, {"X-Deal-Key": "guess"}):
        assert client.get(f"/api/deals/{deal[0]}", headers=headers).status_code == 404
        assert client.post(f"/api/deals/{deal[0]}/run", headers=headers).status_code == 404


def test_the_other_side_chats_and_never_sees_your_limit(client: TestClient):
    deal = new_deal(client, channel="chat", comparables=[47000, 50000])
    run(client, deal)
    reply = say(client, deal, "I can do $560.")
    assert reply.status_code == 200, reply.text
    assert [m["sender"] for m in reply.json()["messages"][-2:]] == ["you", "agent"]
    for secret in ("52000", "limit", "why", "comparables", deal[1]["X-Deal-Key"]):
        assert secret not in reply.text


def test_a_chat_closes_only_when_you_approve(client: TestClient):
    deal = new_deal(client, channel="chat")
    run(client, deal)
    assert say(client, deal, "Ok, deal!").json()["status"] == "waiting_for_approval"
    assert say(client, deal, "Are you there?").status_code == 409
    price = view(client, deal)["price"]
    events(answer(client, deal, action="agree", price=price))
    guest = client.get(f"/api/chat/{deal[0]}").json()
    assert (guest["status"], guest["price"]) == ("agreed", price)


def test_a_pasted_deal_has_no_chat_page(client: TestClient):
    deal = new_deal(client)
    assert client.get(f"/api/chat/{deal[0]}").status_code == 404
    assert client.get("/api/chat/nothing").status_code == 404


def test_an_ai_can_play_the_other_side_of_your_own_item(client: TestClient):
    practice = DEAL | {"title": "Study desk", "asking": 9000, "limit": 7000, "their_limit": 6000}
    response = client.post("/api/practice", json=practice)
    assert response.status_code == 201, response.text
    room = response.json()["room_id"]
    assert response.json()["scenario"]["title"] == "Study desk"
    assert events(client.post(f"/api/rooms/{room}/run"))[-1]["type"] == "approval_required"
    card = events(client.post(f"/api/rooms/{room}/decision", json={"action": "approve"}))[-1]
    assert (card["type"], card["their_limit"]) == ("scorecard", 6000)


def test_a_deal_survives_a_server_restart(tmp_path):
    settings = Settings(deals_db=str(tmp_path / "deals.db"))
    with TestClient(create_app(brains=scripted_brains(), settings=settings)) as before:
        deal = new_deal(before)
        run(before, deal)
    with TestClient(create_app(brains=scripted_brains(), settings=settings)) as after:
        assert view(after, deal)["events"][-1]["type"] == "draft"
        assert events(answer(after, deal, action="walk"))[-1]["type"] == "done"


def test_every_change_to_a_room_is_recorded():
    saved: list[RoomView] = []

    async def record(view: RoomView) -> None:
        saved.append(view)

    with TestClient(create_app(brains=scripted_brains(), record=record)) as test_client:
        room = new_room(test_client)
        events(test_client.post(f"/api/rooms/{room}/run"))
        events(test_client.post(f"/api/rooms/{room}/decision", json={"action": "approve"}))
        test_client.post(f"/api/rooms/{room}/rewind", json={"keep_turns": 2, "style": "tough"})

    assert [view.status for view in saved] == ["negotiating", "awaiting_approval", "agreed", "negotiating"]
    assert {view.room_id for view in saved} == {room}


class OutOfQuota(Exception):
    """What a provider's client raises when its limit is used up."""

    status_code = 429


class LimitedWriter(ScriptedNegotiator):
    """A negotiator whose AI limit can run out; `hiccups` calls fail once for another reason."""

    def __init__(self, available: bool = True, hiccups: int = 0) -> None:
        self.available, self.hiccups, self.calls = available, hiccups, 0

    def draft(self, ctx: TurnContext) -> Draft:
        self.calls += 1
        if not self.available:
            raise OutOfQuota("Rate limit reached")
        if self.calls <= self.hiccups:
            raise Exception("The provider rejected that reply.")
        return super().draft(ctx)


def app_with(writer: LimitedWriter) -> TestClient:
    return TestClient(create_app(brains=replace(scripted_brains(), negotiator=writer), settings=Settings()))


def test_a_used_up_ai_limit_is_reported_at_once_and_the_run_resumes():
    writer = LimitedWriter(available=False)
    with app_with(writer) as client:
        deal = new_deal(client)
        last = run(client, deal)[-1]
        assert last["type"] == "error" and "limit" in last["text"]
        assert writer.calls == 1  # asking again a second later cannot help
        assert events(client.post(f"/api/rooms/{new_room(client)}/run"))[-1]["type"] == "error"
        writer.available = True
        assert run(client, deal)[-1]["type"] == "draft"


def test_a_passing_hiccup_is_still_retried():
    writer = LimitedWriter(hiccups=1)
    with app_with(writer) as client:
        assert run(client, new_deal(client))[-1]["type"] == "draft"
        assert writer.calls == 2


def test_a_chat_picks_up_where_the_ai_limit_stopped_it():
    writer = LimitedWriter()
    with app_with(writer) as client:
        deal = new_deal(client, channel="chat")
        run(client, deal)
        writer.available = False
        refused = say(client, deal, "I can do $560.")
        assert refused.status_code == 503 and "try again" in refused.json()["detail"]
        writer.available = True
        chat = say(client, deal, "I can do $560.").json()  # they press Send again
        assert [m["sender"] for m in chat["messages"]] == ["agent", "you", "agent"]
        writer.available = False
        say(client, deal, "Then $550.")
        writer.available = True
        chat = say(client, deal, "Hello?").json()  # the missing reply first, then this one
        assert [m["sender"] for m in chat["messages"][-4:]] == ["you", "agent", "you", "agent"]
