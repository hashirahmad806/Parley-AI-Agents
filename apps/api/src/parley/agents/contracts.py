"""What each agent's brain is asked and must answer. No context ever holds a limit."""

from dataclasses import dataclass
from typing import Protocol

from parley.domain.rules import price_amounts
from parley.domain.types import Draft, Item, Market, Reply, Side, Speaker, Turn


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
    facts: str = ""  # the listing you pasted (co-pilot)
    ghost: bool = False  # the draft is your own message, which you send yourself
    they_priced: bool = True

    @property
    def planned(self) -> int:
        """The price the concession curve suggests: open low as a buyer, then follow the curve."""
        if self.side == "sell":
            return self.low
        return self.low if self.round_no == 1 else self.high

    @property
    def allowed(self) -> frozenset[int]:
        """Numbers a message may mention: the public listing and chat, plus research for your side."""
        prices = {self.listing, *(t["price"] for t in self.history if t["price"] is not None)}
        said = " ".join([self.facts, *(t["text"] for t in self.history)])
        prices.update(price_amounts(said, self.listing // 4))
        if self.market:
            prices |= {self.market["low"], self.market["high"], self.market["typical"]}
        return frozenset(prices)


class Negotiator(Protocol):
    def draft(self, ctx: TurnContext) -> Draft | None: ...


class Judge(Protocol):
    def check(self, ctx: TurnContext, draft: Draft) -> str | None: ...


class Scout(Protocol):
    def research(self, item: Item) -> Market: ...


class Reader(Protocol):
    def read(self, message: str, *, at_least: int, our_last: int | None, currency: str = "$") -> Reply: ...


@dataclass(frozen=True)
class Brains:
    scout: Scout
    negotiator: Negotiator
    judge: Judge
    reader: Reader
