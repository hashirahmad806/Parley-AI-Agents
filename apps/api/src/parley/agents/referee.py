"""The Referee's judgement call. Its hard rules live in domain/rules.py."""

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from parley.agents.contracts import TurnContext
from parley.agents.negotiator import chat_lines, research_line
from parley.domain.types import Draft

SYSTEM = """You referee a negotiation and check one draft message before it is sent.
Block it if it invents another offer, person, fact or deadline, hints at a private budget or limit,
or is abusive. Claims backed by the market research are fine. Otherwise allow it."""


class VerdictOut(BaseModel):
    allowed: bool
    reason: str


class ClaudeJudge:
    def __init__(self, model: Any):
        self._model = model.with_structured_output(VerdictOut, method="json_schema", include_raw=True)

    def check(self, ctx: TurnContext, draft: Draft) -> str | None:
        prompt = f"Chat:\n{chat_lines(ctx)}\n\n{research_line(ctx)}\n\nDraft from You: {draft.message}"
        verdict = self._model.invoke([SystemMessage(SYSTEM), HumanMessage(prompt)])["parsed"]
        if not isinstance(verdict, VerdictOut):
            return "the referee could not check it"  # fail closed
        return None if verdict.allowed else verdict.reason
