"""The recorder behind the website's replays, run on the free test model."""

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

from parley.domain.scenarios import SCENARIOS
from parley.llm.scripted import scripted_brains
from parley.record import main, record


def test_a_replay_says_what_recorded_it():
    replay = asyncio.run(record("laptop", scripted_brains(), "scripted"))
    assert replay["recorded_with"] == "scripted"
    assert [e["type"] for e in replay["main"]][-2:] == ["approval_required", "scorecard"]


def test_a_walk_away_is_recorded_without_asking_for_approval(monkeypatch):
    monkeypatch.setitem(SCENARIOS["laptop"], "default_limit", 40000)  # below the seller's floor
    replay = asyncio.run(record("laptop", scripted_brains(), "scripted"))
    kinds = [e["type"] for e in replay["main"]]
    assert "approval_required" not in kinds and kinds[-1] == "scorecard"


def test_recording_one_scenario_keeps_the_others(tmp_path, monkeypatch):
    monkeypatch.delenv("PARLEY_BRAINS", raising=False)
    target = tmp_path / "replays.json"
    target.write_text(json.dumps({"laptop": {"kept": True}}), encoding="utf-8")
    asyncio.run(main(target, ["rent"]))
    replays = json.loads(target.read_text(encoding="utf-8"))
    assert list(replays) == ["laptop", "rent"] and replays["laptop"] == {"kept": True}


class Glitch(Exception):
    """Like a provider rejecting its own model's malformed reply."""


def fails_once(method):
    errors = iter([Glitch()])

    def call(*args):
        if error := next(errors, None):
            raise error
        return method(*args)

    return call


def test_a_one_off_model_error_is_retried():
    real = scripted_brains()
    brains = replace(
        real,
        scout=SimpleNamespace(research=fails_once(real.scout.research)),
        negotiator=SimpleNamespace(draft=fails_once(real.negotiator.draft)),
        judge=SimpleNamespace(check=fails_once(real.judge.check)),
    )
    replay = asyncio.run(record("laptop", brains, "scripted"))
    assert replay["main"][-1]["status"] == "agreed"
