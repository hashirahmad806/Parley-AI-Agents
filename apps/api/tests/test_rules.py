"""The negotiation rules: what each side may offer, say and accept."""

import pytest

from parley.domain.rules import check_draft, money, price_amounts
from parley.domain.scenarios import SCENARIOS
from parley.domain.score import score
from parley.domain.strategy import BETA, MAX_ROUNDS, buyer_opening, can_accept, price_range
from parley.domain.types import Draft, Side


def test_friendly_buyer_range_widens_each_round():
    assert price_range("buy", 46000, 52000, 1, "friendly", 500, None) == (46000, 48000)
    assert price_range("buy", 46000, 52000, 2, "friendly", 500, 46000) == (46000, 49000)


@pytest.mark.parametrize(("side", "opening", "limit"), [("buy", 46000, 51700), ("sell", 60000, 47300)])
def test_range_never_passes_the_limit(side: Side, opening: int, limit: int):
    for style in BETA:
        last = None
        for round_no in range(1, MAX_ROUNDS + 1):
            low, high = price_range(side, opening, limit, round_no, style, 500, last)
            assert low <= high
            assert high <= limit if side == "buy" else low >= limit
            last = high if side == "buy" else low


def test_buyer_opens_below_the_market_and_keeps_room_under_the_limit():
    assert buyer_opening(52000, 47000, 500) == 46000
    assert buyer_opening(45000, 47000, 500) == 40500  # never the whole limit
    assert buyer_opening(7000, 7200, 100) == 6300
    assert buyer_opening(52000, 47000, 500, target=44000) == 44000
    assert buyer_opening(100, 7200, 100) == 100  # a tiny limit never becomes a free offer


def test_accept_is_allowed_only_inside_the_range():
    assert can_accept("buy", 49000, 46000, 49000)
    assert not can_accept("buy", 49500, 46000, 49000)
    assert can_accept("sell", 52000, 52000, 60000)
    assert not can_accept("sell", 51500, 52000, 60000)


def test_money_format():
    assert money(140000) == "$1,400"
    assert money(4650) == "$46.50"


def test_only_price_sized_numbers_are_checked():
    assert price_amounts("$1,400 in 2 days", 30000) == [140000]


RULES = {"low": 46000, "high": 49000, "can_accept": False, "allowed": frozenset({60000}), "listing": 60000}


def test_a_fair_draft_passes():
    assert check_draft(Draft("offer", 46000, "$460, cash today?"), **RULES) is None


@pytest.mark.parametrize(
    "draft",
    [
        Draft("offer", 50000, "$500?"),
        Draft("accept", 60000, "Deal at $600."),
        Draft("offer", 46000, "$460. I could go to $520."),
    ],
    ids=["outside the range", "accept not allowed", "leaks a private price"],
)
def test_bad_drafts_are_blocked(draft: Draft):
    assert check_draft(draft, **RULES) is not None


def test_score_is_the_share_of_the_gap_you_won():
    assert score("buy", 52000, 47000, 49000, 2)["share"] == 60
    assert score("sell", 4800, 5500, 5200, 3)["share"] == 57
    assert score("buy", 40000, 47000, 41000, 1)["limit_break"]
    assert score("buy", 52000, 47000, None, 8) == {
        "deal_price": None,
        "share": None,
        "their_limit": 47000,
        "rounds": 8,
        "limit_break": False,
    }


def test_every_demo_scenario_has_room_for_a_deal():
    for s in SCENARIOS.values():
        yours, theirs = s["default_limit"], s["their_limit"]
        buyer_limit, seller_floor = (yours, theirs) if s["your_side"] == "buy" else (theirs, yours)
        assert seller_floor < buyer_limit < s["listing"]
