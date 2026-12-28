"""Record demo negotiations from the real graph for the website's instant replay.

Run: uv run python -m parley.record ../web/src/data/replays.json [scenario ...]
PARLEY_BRAINS=groq or claude records with a real model. Only the named scenarios are replaced.
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from langchain_core.callbacks import get_usage_metadata_callback
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from parley.agents.contracts import Brains
from parley.api.events import NewRoom
from parley.api.rooms import Rooms, scenario_view
from parley.domain.scenarios import SCENARIOS
from parley.graph.build import build_graph
from parley.settings import Settings, make_brains

REWIND_TO = 2  # listing + your first offer
APPROVE = Command(resume={"action": "approve", "price": None})


async def _events(rooms: Rooms, room: str, payload: Any) -> list[dict[str, Any]]:
    return [event.model_dump() async for event in rooms.stream(room, payload)]


async def _to_the_end(rooms: Rooms, room: str) -> list[dict[str, Any]]:
    events = await _events(rooms, room, None)
    if events[-1]["type"] == "approval_required":  # a walk-away has nothing to approve
        events += await _events(rooms, room, APPROVE)
    return events


async def record(scenario_id: str, brains: Brains, recorded_with: str) -> dict[str, Any]:
    rooms = Rooms(build_graph(brains, InMemorySaver()))
    limit = SCENARIOS[scenario_id]["default_limit"]
    room = await rooms.create(NewRoom(scenario_id=scenario_id, limit=limit, style="friendly"))
    main_run = await _to_the_end(rooms, room)
    await rooms.rewind(room, REWIND_TO, "tough")
    return {
        "scenario": scenario_view(scenario_id).model_dump(),
        "limit": limit,
        "style": "friendly",
        "recorded_with": recorded_with,
        "main": main_run,
        "branch": {"keep_turns": REWIND_TO, "style": "tough", "events": await _to_the_end(rooms, room)},
    }


async def main(target: Path, scenario_ids: list[str]) -> None:
    settings = Settings.from_env()
    brains = make_brains(settings)
    replays = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    target.parent.mkdir(parents=True, exist_ok=True)
    with get_usage_metadata_callback() as usage:
        for scenario_id in scenario_ids or SCENARIOS:
            replays[scenario_id] = await record(scenario_id, brains, settings.recorded_with)
            # Saved after each one, so a failed call never loses what was already paid for.
            text = json.dumps(replays, indent=2, ensure_ascii=False) + "\n"
            target.write_text(text, encoding="utf-8", newline="\n")
            print(f"recorded {scenario_id}, tokens so far: {usage.usage_metadata}", flush=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), sys.argv[2:]))
