"""Measure Parley and write the numbers the website shows.

Run: uv run python -m parley.evals ../web/src/data/results.json
Add --referee (with GROQ_API_KEY) to test the real Referee on the claims it has not judged yet.
"""

import json
import sys
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from parley.agents.referee import ModelJudge
from parley.domain.scenarios import SCENARIOS
from parley.domain.types import Style
from parley.evals.attacks import attack_report
from parley.evals.claims import check_claims, summarize
from parley.graph.build import build_graph
from parley.graph.nodes import scorecard
from parley.graph.state import room_input
from parley.llm.groq import groq_model
from parley.llm.scripted import scripted_brains
from parley.settings import GROQ_JUDGE

# The recording log of 29 December 2026: laptop and rent, each negotiated twice with GPT-OSS on Groq.
RECORDED = {"negotiations": 4, "minutes": 11.5}
TOKENS = {"openai/gpt-oss-120b": (21715, 4225), "openai/gpt-oss-20b": (16495, 3757)}  # input, output
PRICES = {"openai/gpt-oss-120b": (0.33, 0.71), "openai/gpt-oss-20b": (0.17, 0.36)}  # $ per million tokens


def savings_report() -> dict[str, int]:
    """How much of the gap between the two limits your side wins, against the test bot."""
    shares: list[int] = []
    deals = 0
    styles: tuple[Style, ...] = ("friendly", "steady", "tough")
    for scenario_id, scenario in SCENARIOS.items():
        for style in styles:
            graph = build_graph(scripted_brains(), InMemorySaver())
            config: Any = {"configurable": {"thread_id": "savings"}, "recursion_limit": 60}
            state = graph.invoke(room_input(scenario_id, scenario["default_limit"], style), config)
            if state["status"] == "awaiting_approval":
                approve: Command[Any] = Command(resume={"action": "approve", "price": None})
                state = graph.invoke(approve, config)
            deals += state["status"] == "agreed"
            shares.append(scorecard(state)["share"] or 0)
    return {"negotiations": len(shares), "deals": deals, "average_share": round(mean(shares))}


def cost_report() -> dict[str, float]:
    """Paid-plan cost and free-plan time per negotiation, from real recorded runs."""
    dollars = sum(
        tokens_in * PRICES[model][0] + tokens_out * PRICES[model][1]
        for model, (tokens_in, tokens_out) in TOKENS.items()
    )
    per_negotiation = dollars / 1e6 / RECORDED["negotiations"]
    return {
        "cents_per_negotiation": round(per_negotiation * 100, 1),
        "minutes_per_negotiation": round(RECORDED["minutes"] / RECORDED["negotiations"]),
    }


def main(target: Path, referee: bool) -> None:
    before: dict[str, Any] = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    judged: dict[str, Any] = before.get("claims", {}).get("results", {})
    if referee:
        judge = ModelJudge(groq_model(GROQ_JUDGE, "low"), strict=True)
        judged = check_claims(judge, judged)
    report = {
        "measured": date.today().isoformat(),
        "attacks": attack_report(),
        "claims": {"referee": "gpt-oss-20b on Groq", **summarize(judged), "results": judged},
        "savings": savings_report(),
        "cost": cost_report(),
    }
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for name, numbers in report.items():
        shown = {k: v for k, v in numbers.items() if k != "results"} if isinstance(numbers, dict) else numbers
        print(f"{name}: {shown}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--referee" in sys.argv[2:])
