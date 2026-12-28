"""Record demo negotiations from the real graph for the website's instant replay.

Run: uv run python -m parley.record ../web/src/data/replays.json
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from parley.api.events import NewRoom
from parley.api.rooms import Rooms, scenario_view
from parley.domain.scenarios import SCENARIOS
from parley.graph.build import build_graph
from parley.llm.scripted import scripted_brains

REWIND_TO = 2  # listing + your first offer
APPROVE = Command(resume={"action": "approve", "price": None})


async def _events(rooms: Rooms, room: str, payload: Any) -> list[dict[str, Any]]:
    return [event.model_dump() async for event in rooms.stream(room, payload)]


async def record(scenario_id: str) -> dict[str, Any]:
    rooms = Rooms(build_graph(scripted_brains(), InMemorySaver()))
    limit = SCENARIOS[scenario_id]["default_limit"]
    room = await rooms.create(NewRoom(scenario_id=scenario_id, limit=limit, style="friendly"))
    main = await _events(rooms, room, None) + await _events(rooms, room, APPROVE)
    await rooms.rewind(room, REWIND_TO, "tough")
    branch = await _events(rooms, room, None) + await _events(rooms, room, APPROVE)
    return {
        "scenario": scenario_view(scenario_id).model_dump(),
        "limit": limit,
        "style": "friendly",
        "main": main,
        "branch": {"keep_turns": REWIND_TO, "style": "tough", "events": branch},
    }


async def main(target: Path) -> None:
    replays = {scenario_id: await record(scenario_id) for scenario_id in SCENARIOS}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(replays, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
