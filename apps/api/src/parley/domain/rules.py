"""Hard rules every message passes before anyone sees it."""

import re

from parley.domain.types import Draft

_AMOUNT = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?")


def money(cents: int, currency: str = "$") -> str:
    whole, part = divmod(cents, 100)
    return f"{currency}{whole:,}" + (f".{part:02d}" if part else "")


def accept_line(speaker: str, price: str) -> str:
    """Your agent never commits you: a deal counts only after you approve it."""
    return f"{price} could work. Let me confirm." if speaker == "you" else f"Deal at {price}."


def price_amounts(text: str, at_least: int) -> list[int]:
    """Numbers in the text big enough to be prices, in cents."""
    cents = (round(float(match.replace(",", "")) * 100) for match in _AMOUNT.findall(text))
    return [value for value in cents if value >= at_least]


def check_draft(
    draft: Draft, *, low: int, high: int, can_accept: bool, allowed: frozenset[int], listing: int
) -> str | None:
    """Why this draft is blocked, or None if it may be sent."""
    if draft.action == "accept" and not can_accept:
        return "accepting is not allowed yet"
    if draft.action == "offer" and not low <= draft.price <= high:
        return "the price is outside this round's range"
    # A private number (like a limit) is never in the allowed set, so it can't slip through.
    if set(price_amounts(draft.message, listing // 4)) - allowed - {draft.price}:
        return "the message mentions a price that is not public"
    return None
