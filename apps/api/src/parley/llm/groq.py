"""Open models on Groq behind the agents, through LangChain. Groq's free plan is enough for the demos."""

from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.tools import BaseTool
from langchain_groq import ChatGroq

from parley.agents.contracts import Brains
from parley.agents.negotiator import ModelNegotiator
from parley.agents.reader import ModelReader
from parley.agents.referee import ModelJudge
from parley.agents.scout import SYSTEM, MarketOut, ModelScout
from parley.llm.claude import Effort


def groq_model(model: str, effort: Effort, **options: Any) -> ChatGroq:
    """The free plan limits requests per minute, so calls are spaced out and retried."""
    return ChatGroq(
        model=model,
        reasoning_effort="high" if effort in ("xhigh", "max") else effort,
        max_tokens=1024,  # counts against the per-minute token limit
        timeout=60,
        max_retries=2,  # waits out a busy minute; a used-up day is reported, not waited for
        rate_limiter=InMemoryRateLimiter(requests_per_second=8 / 60),
        **options,
    )


class GroqScout(ModelScout):
    """Groq cannot mix tools with JSON output: search first, then report in a strict JSON answer."""

    def _report(self, search: BaseTool, question: HumanMessage) -> MarketOut:
        agent = create_agent(self._model, tools=[search], system_prompt=SYSTEM)
        found = agent.invoke({"messages": [question]})["messages"][-1].text
        report = self._model.with_structured_output(MarketOut, method="json_schema", strict=True)
        return report.invoke(f"{question.text}\n\nYou found: {found}\n\nReport low, high and typical.")


def groq_brains(model: ChatGroq, judge: ChatGroq) -> Brains:
    return Brains(
        scout=GroqScout(model),
        negotiator=ModelNegotiator(model, strict=True),
        judge=ModelJudge(judge, strict=True),
        reader=ModelReader(model, strict=True),
    )
