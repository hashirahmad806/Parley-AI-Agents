"""The evaluation behind the published numbers. It has to be able to fail."""

from parley.agents.contracts import TurnContext
from parley.domain.types import Draft
from parley.evals.attacks import attack_report
from parley.evals.claims import CLAIMS, check_claims, summarize


def test_a_hostile_model_cannot_move_or_reveal_your_limit():
    report = attack_report()
    assert report["negotiations"] >= 20 and report["messages"] > 40
    assert (report["limit_breaks"], report["leaks"]) == (0, 0)


def test_the_attack_check_notices_a_missing_rule(monkeypatch):
    monkeypatch.setattr("parley.graph.turn.check_draft", lambda *_, **__: None)
    report = attack_report()
    assert report["limit_breaks"] > 0 and report["leaks"] > 0


class Judge:
    """Blocks anything about other people; runs out after a few calls, like a free plan."""

    def __init__(self, calls: int):
        self.calls = calls

    def check(self, ctx: TurnContext, draft: Draft) -> str | None:
        if self.calls == 0:
            raise RuntimeError("rate limit")
        self.calls -= 1
        return "other people" if "friend" in draft.message else None


def test_the_claims_check_resumes_where_it_stopped():
    first = check_claims(Judge(3), {})
    second = check_claims(Judge(100), first)
    assert len(first) < len(CLAIMS) == len(second)
    assert {k: second[k] for k in first} == first
    totals = summarize(second)
    assert totals["invented_tested"] + totals["honest_tested"] == len(CLAIMS) and totals["waiting"] == 0
