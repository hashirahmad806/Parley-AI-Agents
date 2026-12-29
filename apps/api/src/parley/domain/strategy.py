"""Code decides how far each side may go in a round; a brain picks a price inside that range."""

from math import ceil, floor, log10

from parley.domain.types import Side, Style

MAX_ROUNDS = 8
# Time-based concession: beta < 1 holds firm until late, beta > 1 gives way early.
BETA: dict[Style, float] = {"tough": 0.5, "steady": 1.0, "friendly": 2.0, "eager": 4.0}


def _snap(value: float, step: int, *, down: bool) -> int:
    return (floor(value / step) if down else ceil(value / step)) * step


def price_step(listing: int) -> int:
    """A round step near 1% of the asking price, never below one unit."""
    target = max(listing / 100, 100)
    base = 10 ** floor(log10(target))
    return max(size * base for size in (1, 2, 5) if size * base <= target)


def buyer_opening(limit: int, anchor: int, step: int, target: int | None = None) -> int:
    """Start at your target, or a little under the anchor price with a tenth of your limit
    kept back to bargain with. Never above your limit."""
    start = min(target, limit) if target else min(anchor * 0.98, limit * 9 // 10)
    return max(_snap(start, step, down=True), min(step, limit))  # never a price of nothing


def price_range(
    side: Side, opening: int, limit: int, round_no: int, style: Style, step: int, last: int | None
) -> tuple[int, int]:
    """From your last offer up to (or down to) where the concession curve has reached this round."""
    curve = opening + (limit - opening) * (round_no / MAX_ROUNDS) ** (1 / BETA[style])
    if side == "buy":
        low = opening if last is None else last
        return low, max(low, _snap(curve, step, down=True))
    high = opening if last is None else last
    return min(high, _snap(curve, step, down=False)), high


def can_accept(side: Side, standing: int, low: int, high: int) -> bool:
    return standing <= high if side == "buy" else standing >= low


def within_limit(side: Side, price: int, limit: int) -> bool:
    return price <= limit if side == "buy" else price >= limit
