"""Hard rules every message passes before anyone sees it."""

import re

from parley.domain.types import Draft, Reply

# A number, with an optional "k" for thousands ("45k").
_AMOUNT = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(\s?k\b)?", re.I)
_YES = re.compile(
    r"\b(deal|agreed|accept(ed)?|ok(ay)?|sounds good|that works|works for (me|us)|yes|sure|done)\b", re.I
)
_NO = re.compile(r"\b(no|not|can't|cannot|won't|don't)\b", re.I)


def money(cents: int, currency: str = "$") -> str:
    whole, part = divmod(cents, 100)
    gap = " " if currency[-1:].isalpha() else ""  # "Rs 45,000", but "$460"
    return f"{currency}{gap}{whole:,}" + (f".{part:02d}" if part else "")


def accept_line(speaker: str, price: str, ghost: bool = False) -> str:
    """Your agent never commits you: a deal counts only after you approve it."""
    if ghost:  # a message you send yourself
        return f"{price} works for me."
    return f"{price} could work. Let me confirm." if speaker == "you" else f"Deal at {price}."


def price_amounts(text: str, at_least: int) -> list[int]:
    """Numbers in the text big enough to be prices, in cents."""
    found = _AMOUNT.findall(text)
    cents = (round(float(number.replace(",", "")) * (100_000 if k else 100)) for number, k in found)
    return [value for value in cents if value >= at_least]


def plain_reading(message: str, at_least: int, our_last: int | None) -> Reply:
    """What their message says, by simple rules: their latest price, or a clear yes to yours."""
    prices = price_amounts(message, at_least)
    price = prices[-1] if prices else None
    yes = bool(_YES.search(message)) and not _NO.search(message)
    return Reply(price, accepts=yes and our_last is not None and price in (None, our_last))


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
