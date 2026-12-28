"""What each agent's brain is asked and must answer. No context ever holds a limit."""

from dataclasses import dataclass
from typing import Protocol

from parley.domain.types import Draft, Market, Scenario, Side, Speaker, Turn


@dataclass(frozen=True)
class TurnContext:
    speaker: Speaker
    side: Side
    item: str
    currency: str
    listing: int
    sweetener: str
    standing: int  # the other side's current offer
    low: int
    high: int
    can_accept: bool
    round_no: int
    history: tuple[Turn, ...]
    market: Market | None = None  # research is only given to your side
    attempt: int = 1
    feedback: str | None = None

    @property
    def planned(self) -> int:
        """The price the concession curve suggests: open low as a buyer, then follow the curve."""
        if self.side == "sell":
            return self.low
        return self.low if self.round_no == 1 else self.high

    @property
    def allowed(self) -> frozenset[int]:
        """Prices a message may mention: the public chat, plus research for your side."""
        prices = {self.listing, *(t["price"] for t in self.history if t["price"] is not None)}
        if self.market:
            prices |= {self.market["low"], self.market["high"], self.market["typical"]}
        return frozenset(prices)


class Negotiator(Protocol):
    def draft(self, ctx: TurnContext) -> Draft | None: ...


class Judge(Protocol):
    def check(self, ctx: TurnContext, draft: Draft) -> str | None: ...


class Scout(Protocol):
    def research(self, scenario: Scenario) -> Market: ...


@dataclass(frozen=True)
class Brains:
    scout: Scout
    negotiator: Negotiator
    judge: Judge
