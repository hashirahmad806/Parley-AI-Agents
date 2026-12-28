"""Postgres (Supabase or local): LangGraph's checkpoints, plus one readable row per negotiation."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from parley.api.events import RoomView

# Row level security with no policies: Supabase's public API can read nothing. The server
# connects as the tables' owner, which is not affected.
SCHEMA = """
create table if not exists negotiations (
    room_id text primary key,
    scenario_id text not null,
    style text not null,
    price_limit integer not null,
    status text not null,
    deal_price integer,
    events jsonb not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
alter table negotiations enable row level security;
alter table checkpoints enable row level security;
alter table checkpoint_blobs enable row level security;
alter table checkpoint_writes enable row level security;
alter table checkpoint_migrations enable row level security;
"""

SAVE = """
insert into negotiations (room_id, scenario_id, style, price_limit, status, deal_price, events)
values (%s, %s, %s, %s, %s, %s, %s)
on conflict (room_id) do update set
    style = excluded.style, status = excluded.status, deal_price = excluded.deal_price,
    events = excluded.events, updated_at = now()
"""

Pool = AsyncConnectionPool[Any]


@asynccontextmanager
async def open_database(url: str) -> AsyncGenerator[tuple[AsyncPostgresSaver, "Archive"]]:
    # A pool that checks connections, because hosted databases drop idle ones.
    # No prepared statements, so Supabase's transaction pooler works too.
    pool: Pool = AsyncConnectionPool(
        url,
        kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None},
        check=AsyncConnectionPool.check_connection,
        max_size=5,
        open=False,
    )
    async with pool:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        async with pool.connection() as connection:
            await connection.execute(SCHEMA)
        yield saver, Archive(pool)


class Archive:
    def __init__(self, pool: Pool):
        self.pool = pool

    async def save(self, view: RoomView) -> None:
        deal_price = next((e.deal_price for e in view.events if e.type == "scorecard"), None)
        events = Jsonb([event.model_dump() for event in view.events])
        row = (view.room_id, view.scenario.id, view.style, view.limit, view.status, deal_price, events)
        async with self.pool.connection() as connection:
            await connection.execute(SAVE, row)
