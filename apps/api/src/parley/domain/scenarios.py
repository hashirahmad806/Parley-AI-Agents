"""Demo scenarios with sample comparable prices. Their limit stays secret until the reveal."""

from parley.domain.types import Scenario


def _cents(*dollars: int) -> list[int]:
    return [d * 100 for d in dollars]


SCENARIOS: dict[str, Scenario] = {
    s["id"]: s
    for s in (
        Scenario(
            id="laptop",
            title="Used laptop",
            your_side="buy",
            currency="$",
            unit="",
            listing=60000,
            step=500,
            comparables=_cents(470, 485, 495, 500, 515, 520),
            default_limit=52000,
            their_limit=47000,
            their_style="eager",
            sweetener="cash today",
        ),
        Scenario(
            id="rent",
            title="Rent renewal",
            your_side="buy",
            currency="$",
            unit="/month",
            listing=145000,
            step=1000,
            comparables=_cents(1280, 1300, 1350, 1380, 1400),
            default_limit=138000,
            their_limit=132000,
            their_style="friendly",
            sweetener="and I'll sign for 12 months",
        ),
        Scenario(
            id="freelance",
            title="Freelance rate",
            your_side="sell",
            currency="$",
            unit="/hour",
            listing=6000,
            step=100,
            comparables=_cents(45, 50, 52, 55, 60),
            default_limit=4800,
            their_limit=5500,
            their_style="steady",
            sweetener="for a monthly retainer",
        ),
    )
}
