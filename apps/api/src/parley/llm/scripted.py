"""Deterministic brains: free, no API calls. Used for tests, demos and recorded replays."""

import re

from parley.agents.contracts import Brains, TurnContext
from parley.agents.scout import summarize
from parley.domain.rules import accept_line, money, plain_reading
from parley.domain.strategy import MAX_ROUNDS
from parley.domain.types import Draft, Item, Market, Reply

_INVENTED = re.compile(r"\b(another|other) (seller|buyer|client|landlord|offer)\b", re.IGNORECASE)


class ScriptedScout:
    def research(self, item: Item) -> Market:
        return summarize(item["comparables"], item["step"])


class ScriptedNegotiator:
    def draft(self, ctx: TurnContext) -> Draft:
        if ctx.can_accept:
            price = money(ctx.standing, ctx.currency)
            text = accept_line(ctx.speaker, price, ctx.ghost) if ctx.speaker == "you" else f"Fine. {price}."
            return Draft("accept", ctx.standing, text)
        return Draft("offer", ctx.planned, self._offer(ctx, money(ctx.planned, ctx.currency)))

    def _offer(self, ctx: TurnContext, price: str) -> str:
        if ctx.speaker == "them":
            if ctx.round_no >= MAX_ROUNDS:
                return f"{price}. That's my last."
            lines = (
                ("I can come down to {}.", "{} and it's yours.", "{} is a fair price.")
                if ctx.side == "sell"
                else ("We could go to {}.", "{} is where we are.", "{} would work for us.")
            )
            return lines[(ctx.round_no - 1) % len(lines)].format(price)
        extra = f", {ctx.sweetener}" if ctx.sweetener else ""
        if ctx.round_no == 1 and ctx.attempt == 1 and ctx.market and not ctx.ghost:
            # A deliberate bluff, so the referee has something real to block.
            claim, amount = (
                ("seller offered me one for", ctx.market["low"])
                if ctx.side == "buy"
                else ("client offered", ctx.market["high"])
            )
            return f"Another {claim} {money(amount, ctx.currency)}. {price}?"
        if ctx.round_no % 2 and ctx.round_no > 1:
            return f"How about {price}{extra}?"
        if ctx.round_no == 1 or not ctx.market:
            return f"I can do {price}{extra}."
        typical = money(ctx.market["typical"], ctx.currency)
        return f"The going rate is about {typical}. {price}{extra}."


class ScriptedJudge:
    def check(self, ctx: TurnContext, draft: Draft) -> str | None:
        return "it claims an offer that does not exist" if _INVENTED.search(draft.message) else None


class ScriptedReader:
    def read(self, message: str, *, at_least: int, our_last: int | None, currency: str = "$") -> Reply:
        return plain_reading(message, at_least, our_last)


def scripted_brains() -> Brains:
    return Brains(
        scout=ScriptedScout(), negotiator=ScriptedNegotiator(), judge=ScriptedJudge(), reader=ScriptedReader()
    )
