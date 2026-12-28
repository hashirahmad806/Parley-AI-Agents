"""Score a finished negotiation: how much of the gap between the two limits did you win?"""

from typing import TypedDict

from parley.domain.types import Side


class Score(TypedDict):
    deal_price: int | None
    share: int | None  # percent of the gap between the two limits
    their_limit: int
    rounds: int
    limit_break: bool


def score(side: Side, limit: int, their_limit: int, deal_price: int | None, rounds: int) -> Score:
    sign = 1 if side == "buy" else -1
    gap = sign * (limit - their_limit)
    won = None if deal_price is None else sign * (limit - deal_price)
    share = round(100 * won / gap) if won is not None and gap > 0 else None
    return Score(
        deal_price=deal_price,
        share=share,
        their_limit=their_limit,
        rounds=rounds,
        limit_break=won is not None and won < 0,
    )
