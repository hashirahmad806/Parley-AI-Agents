"""The Scout: what similar things really sell for."""

from statistics import median
from typing import Any

from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel

from parley.domain.rules import money
from parley.domain.types import Market, Scenario


def summarize(prices: list[int], step: int) -> Market:
    """Low, high and a round 'typical' price from comparable listings."""
    typical = round(median(prices) / (2 * step)) * 2 * step
    return Market(low=min(prices), high=max(prices), typical=typical, count=len(prices))


SYSTEM = "Search the listings, then report the low, high and typical price."


class MarketOut(BaseModel):
    low: float
    high: float
    typical: float


class ModelScout:
    """A LangChain agent that searches the comparable listings and reports the range."""

    def __init__(self, model: Any):
        self._model = model

    def research(self, scenario: Scenario) -> Market:
        prices = scenario["comparables"]

        @tool
        def search_listings() -> str:
            """Recent comparable listings for this item."""
            return ", ".join(money(price, scenario["currency"]) for price in prices)

        question = HumanMessage(f"What do similar ones go for: {scenario['title']}?")
        out = self._report(search_listings, question)
        data = summarize(prices, scenario["step"])

        def inside_the_data(value: float) -> int:  # code checks the agent's numbers
            return min(max(round(value * 100), data["low"]), data["high"])

        return Market(
            low=inside_the_data(out.low),
            high=inside_the_data(out.high),
            typical=inside_the_data(out.typical),
            count=data["count"],
        )

    def _report(self, search: BaseTool, question: HumanMessage) -> MarketOut:
        agent = create_agent(
            self._model, tools=[search], system_prompt=SYSTEM, response_format=ProviderStrategy(MarketOut)
        )
        return agent.invoke({"messages": [question]})["structured_response"]
