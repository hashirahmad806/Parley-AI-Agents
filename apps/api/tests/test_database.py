"""Saving to a real Postgres. Runs only when TEST_DATABASE_URL is set."""

import asyncio
import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from parley.api.app import create_app
from parley.llm.scripted import scripted_brains
from parley.settings import Settings

URL = os.getenv("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

TABLES = ["checkpoint_blobs", "checkpoint_migrations", "checkpoint_writes", "checkpoints", "negotiations"]


def client() -> TestClient:
    app = create_app(brains=scripted_brains(), settings=Settings(database_url=URL))
    # psycopg cannot use Windows' default event loop.
    return TestClient(app, backend_options={"loop_factory": asyncio.SelectorEventLoop})


def test_a_negotiation_survives_a_restart_and_is_readable():
    with client() as first:
        room = first.post("/api/rooms", json={"scenario_id": "laptop", "limit": 52000}).json()["room_id"]
        first.post(f"/api/rooms/{room}/run")

    with client() as second:
        assert second.get(f"/api/rooms/{room}").json()["status"] == "awaiting_approval"
        second.post(f"/api/rooms/{room}/decision", json={"action": "approve"})

    with psycopg.connect(URL) as db:
        row = db.execute(
            "select status, price_limit, deal_price, jsonb_array_length(events) from negotiations"
            " where room_id = %s",
            (room,),
        ).fetchone()
    assert row is not None
    status, price_limit, deal_price, events = row
    assert (status, price_limit) == ("agreed", 52000) and deal_price <= 52000 and events > 2


def test_every_table_is_locked_against_the_public_api():
    with client():
        pass
    with psycopg.connect(URL) as db:
        locked = db.execute(
            "select relname from pg_class where relname = any(%s) and relrowsecurity order by 1", (TABLES,)
        ).fetchall()
    assert [name for (name,) in locked] == TABLES
