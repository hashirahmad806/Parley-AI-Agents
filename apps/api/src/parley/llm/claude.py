"""Claude behind the agents, through LangChain."""

from typing import Any, Literal

from langchain_anthropic import ChatAnthropic

from parley.agents.contracts import Brains
from parley.agents.negotiator import ClaudeNegotiator
from parley.agents.referee import ClaudeJudge
from parley.agents.scout import ClaudeScout

Effort = Literal["low", "medium", "high", "xhigh", "max"]


def claude_model(model: str, effort: Effort, **options: Any) -> ChatAnthropic:
    """Thinking is always on for this model and effort sets its depth. Refusals fall back server-side."""
    return ChatAnthropic(
        model_name=model,
        max_tokens_to_sample=4000,
        effort=effort,
        timeout=60,
        max_retries=2,
        betas=["server-side-fallback-2026-07-01"],
        model_kwargs={"fallbacks": "default"},
        **options,
    )


def claude_brains(model: ChatAnthropic) -> Brains:
    return Brains(scout=ClaudeScout(model), negotiator=ClaudeNegotiator(model), judge=ClaudeJudge(model))
