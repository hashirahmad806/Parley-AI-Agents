"""The web API: rooms, live events, approval, rewind, and what it must never do."""

import json
import time
from dataclasses import replace
from typing import Any

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient

from parley.api.app import create_app
from parley.api.events import RoomView
from parley.domain.types import Market, Scenario
from parley.llm.scripted import ScriptedScout, scripted_brains
from parley.settings import Settings

LAPTOP = {"scenario_id": "laptop", "limit": 52000, "style": "friendly"}


def events(response: httpx.Response) -> list[dict[str, Any]]:
    assert response.status_code == 200, response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


@pytest.fixture
def client():
    with TestClient(create_app(brains=scripted_brains())) as test_client:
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
