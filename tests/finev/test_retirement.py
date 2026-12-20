"""Tests for the earliest retirement age and the highest withdrawal.

The plans of :func:`_profile` and :func:`_cash` have no growth, inflation,
interest or tax, so every expected value follows from adding up payments. A
plan starts with a month without payments and pays in the month of the end
age, so retiring at 62 with the end age 64 means 25 withdrawals.
"""

from __future__ import annotations

import random
from copy import deepcopy
from dataclasses import replace
from typing import Any

import pytest
from test_uncertainty import _random_case

from finev.forecast import borrows_for_living_costs, forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.retirement import (
    WITHDRAWAL_LIMIT,
    RetirementAnswers,
    search_answers,
)

type Inputs = tuple[UserProfile, list[Asset], WithdrawalPlan]


def _profile(**overrides: Any) -> UserProfile:
    values: dict[str, Any] = {
        "current_age_years": 60,
        "retirement_age": 62,
        "end_age": 64,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**values | overrides)


def _cash(value: float, contribution: float = 0.0) -> Asset:
    return Asset(
        "Cash",
        AssetType.CASH,
        value,
        annual_gain_rate=0.0,
        monthly_contribution=contribution,
    )


def _notgroschen(value: float, contribution: float, top_up: float) -> Asset:
    return replace(
        _cash(value, contribution),
        name="Notgroschen",
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=top_up,
    )


def _plan(monthly: float, pension: float = 0.0) -> WithdrawalPlan:
    return WithdrawalPlan(
        monthly_withdrawal=monthly,
        state_pension=StatePension(
            current_monthly_amount=pension, adjustment_rate=0.0
        ),
    )


def _house(price: float, age: int) -> Asset:
    return Asset(
        "House",
        AssetType.INVESTMENT,
        0.0,
        investment_kind=InvestmentKind.ONE_TIME,
        investment_amount=price,
        investment_age=age,
    )


def _answers(*inputs: Any) -> RetirementAnswers:
    """Run the whole search without a pause."""
    search = search_answers(*inputs)
    while True:
        try:
            next(search)
        except StopIteration as finished:
            return finished.value


def _works(inputs: Inputs, age: int, monthly: float) -> bool:
    profile, assets, plan = inputs
    return not borrows_for_living_costs(
        replace(profile, retirement_age=age),
        assets,
        replace(plan, monthly_withdrawal=monthly),
    )


@pytest.mark.parametrize(
    ("savings", "contribution", "expected"),
    [
        # At 60, 48 withdrawals of 1,000.
        (48_000, 0, 60),
        (47_999, 0, 61),
        # At 62: 12,000 + 23 contributions cover 25 withdrawals. At 61:
        # 12,000 + 11 contributions do not cover 37.
        (12_000, 1_000, 62),
        # One withdrawal remains at the end age itself.
        (1_000, 0, 64),
        (999, 0, None),
    ],
)
@pytest.mark.spec("RET-01")
def test_earliest_age_by_hand(
    savings: float, contribution: float, expected: int | None
) -> None:
    age = _answers(
        _profile(), [_cash(savings, contribution)], _plan(1_000)
    ).age

    assert (age.normal, age.worst, age.best) == (expected,) * 3
    assert age.fails_again_at is None


@pytest.mark.parametrize(
    ("savings", "expected"),
    [
        (12_000, 480),  # 12,000 / 25
        (12_249, 480),  # 489.96 is rounded down
        (12_250, 490),
        (249, 0),  # 9.96
        (0, 0),
    ],
)
@pytest.mark.spec("RET-02")
def test_highest_withdrawal_by_hand(savings: float, expected: int) -> None:
    # The entered withdrawal does not matter for this answer.
    for entered in (0, 5_000):
        result = _answers(_profile(), [_cash(savings)], _plan(entered))
        assert result.withdrawal.normal == expected


@pytest.mark.spec("RET-02")
def test_highest_withdrawal_is_in_todays_money() -> None:
    # Withdrawals rise by 10% a year, so the same savings pay less than the
    # 480 a month without inflation, and the first withdrawal is higher.
    profile = _profile(average_inflation_rate=0.1)
    assets = [_cash(12_000)]

    highest = _answers(profile, assets, _plan(0)).withdrawal.normal

    assert highest == 360
    first = forecast_wealth(profile, assets, _plan(highest))["net_cashflow"]
    assert -first[24] == pytest.approx(360 * 1.1**2)


@pytest.mark.spec("RET-02")
def test_a_withdrawal_without_an_upper_limit_stops_at_the_cap() -> None:
    result = _answers(_profile(), [_cash(1e12)], _plan(1_000))
    assert result.withdrawal.normal == WITHDRAWAL_LIMIT


@pytest.mark.spec("RET-03")
def test_debt_from_a_purchase_is_not_borrowing_for_living_costs() -> None:
    # The pension pays the living costs and the house is bought on credit:
    # the total is negative, but nothing is borrowed to live on.
    profile = _profile(current_age_years=67, retirement_age=67, end_age=70)
    inputs = (profile, [_house(20_000, 68)], _plan(800, pension=1_000))

    assert forecast_wealth(*inputs)["total"].min() < -10_000
    assert _answers(*inputs).age.normal == 67


@pytest.mark.spec("RET-03")
def test_a_purchase_counts_once_it_takes_the_money_to_live_on() -> None:
    # 48,000 last from 60 to 64. The house takes 10,000 of it.
    with_house = [_cash(48_000), _house(10_000, 61)]

    assert _answers(_profile(), [_cash(48_000)], _plan(1_000)).age.normal == 60
    assert _answers(_profile(), with_house, _plan(1_000)).age.normal == 61


@pytest.mark.spec("RET-03")
def test_repaid_borrowing_still_counts() -> None:
    # Nothing to live on until an inheritance at 63 repays all debt.
    estate = Asset(
        "Estate",
        AssetType.INHERITANCE,
        0.0,
        inheritance_gross_amount=100_000.0,
        inheritance_age=63,
    )
    inputs = (_profile(), [_cash(0), estate], _plan(1_000))

    assert forecast_wealth(*inputs)["total"].iloc[-1] > 0
    assert _answers(*inputs).age.normal == 63


@pytest.mark.spec("RET-04")
def test_a_later_age_can_fail_again() -> None:
    # 6,000 pay 48 withdrawals of 100. Every month of work adds 5,000 to a
    # Notgroschen. Its later top-ups then use up the cash.
    buffer = _notgroschen(0, 5_000, 0.12)
    inputs = (_profile(), [_cash(6_000), buffer], _plan(100))

    assert [_works(inputs, age, 100) for age in range(60, 65)] == [
        True,
        False,
        False,
        False,
        True,
    ]
    age = _answers(*inputs).age
    assert (age.normal, age.fails_again_at) == (60, 61)


@pytest.mark.spec("RET-04")
def test_a_higher_withdrawal_can_work_where_a_lower_one_fails() -> None:
    # The higher withdrawal leaves less for the top-up of the Notgroschen.
    buffer = _notgroschen(50_000, 0, 0.05)
    profile = _profile(retirement_age=60)
    inputs = (profile, [_cash(11_000), buffer], _plan(0))

    assert [_works(inputs, 60, step * 10) for step in range(5)] == [
        True,
        False,
        True,
        True,
        False,
    ]
    assert _answers(*inputs).withdrawal.normal == 30


@pytest.mark.parametrize(
    ("keeps_paying", "expected"), [(False, 20), (True, 0)]
)
@pytest.mark.spec("RET-06")
def test_a_depot_that_keeps_paying_in_retirement_is_respected(
    keeps_paying: bool, expected: int
) -> None:
    # 315 last for 12 withdrawals of 20, unless the depot takes 300 a month
    # right from the first one.
    depot = Asset(
        "Depot",
        AssetType.ALTERSVORSORGEDEPOT,
        0.0,
        monthly_contribution=300.0,
        annual_gain_rate=0.0,
        avd_contribute_after_retirement=keeps_paying,
    )
    profile = _profile(retirement_age=60, end_age=61)

    result = _answers(profile, [_cash(315), depot], _plan(0))

    assert result.withdrawal.normal == expected


def _random_inputs(rng: random.Random) -> Inputs:
    """Draw a short plan, so that every age and amount can be tried."""
    profile, assets, plan = _random_case(rng)
    age = rng.randint(58, 66)
    profile = replace(
        profile,
        current_age_years=age,
        retirement_age=age + rng.randint(-1, 4),
        end_age=age + rng.randint(5, 8),
    )
    factor = rng.choice([0.1, 0.4, 1.0])
    assets = [
        replace(asset, current_value=asset.current_value * factor)
        for asset in assets
    ]
    return profile, assets, plan


@pytest.mark.spec("RET-01", "RET-02", "RET-04")
def test_answers_match_trying_everything_in_random_plans() -> None:
    rng = random.Random(11)
    found = set()
    for _ in range(8):
        inputs = _random_inputs(rng)
        profile, _, plan = inputs
        result = _answers(*inputs)

        ages = range(profile.current_age_years, profile.end_age + 1)
        works = [_works(inputs, a, plan.monthly_withdrawal) for a in ages]
        earliest = ages[works.index(True)] if any(works) else None
        assert result.age.normal == earliest
        failing_later = [
            age
            for age, ok in zip(ages, works, strict=True)
            if not ok and earliest is not None and age > earliest
        ]
        assert result.age.fails_again_at == min(failing_later, default=None)

        highest = result.withdrawal.normal
        assert highest == max(
            amount
            for amount in range(0, highest + 500, 10)
            if _works(inputs, profile.retirement_age, amount)
        )
        found.add(earliest)
    assert len(found) > 3


def _at_ends(inputs: Inputs, rates: str, inflation: str) -> Inputs:
    """Move every rate to one end of its bounds, without using the engine."""
    profile, assets, plan = inputs
    return (
        replace(
            profile,
            average_inflation_rate=getattr(
                profile, f"average_inflation_rate_{inflation}"
            ),
            average_inflation_rate_lower=None,
            average_inflation_rate_upper=None,
        ),
        [
            replace(
                asset,
                annual_gain_rate=getattr(asset, f"annual_gain_rate_{rates}")
                or asset.annual_gain_rate,
                annual_gain_rate_lower=None,
                annual_gain_rate_upper=None,
            )
            for asset in assets
        ],
        plan,
    )


@pytest.mark.parametrize("part_time", [False, True])
@pytest.mark.spec("RET-05")
def test_worst_and_best_case_are_the_extremes_of_the_range_cases(
    part_time: bool,
) -> None:
    profile = _profile(
        retirement_age=63,
        end_age=75,
        average_inflation_rate=0.02,
        average_inflation_rate_lower=0.0,
        average_inflation_rate_upper=0.08,
    )
    etf = Asset(
        "ETF",
        AssetType.ETF,
        60_000.0,
        monthly_contribution=500.0,
        annual_gain_rate=0.04,
        annual_gain_rate_lower=0.03,
        annual_gain_rate_upper=0.05,
    )
    job = Asset(
        "Job",
        AssetType.PART_TIME_INCOME,
        0.0,
        active=part_time,
        job_monthly_income=1_500.0,
        job_start_age=60,
        job_end_age=74,
    )
    inputs = (profile, [etf, job], _plan(1_200))
    pairs = [("lower", "upper"), ("upper", "lower")]
    if part_time:
        pairs += [("lower", "lower"), ("upper", "upper")]
    unbounded = (
        replace(
            profile,
            average_inflation_rate_lower=None,
            average_inflation_rate_upper=None,
        ),
        [
            replace(
                etf, annual_gain_rate_lower=None, annual_gain_rate_upper=None
            ),
            job,
        ],
        inputs[2],
    )
    cases = [_answers(*unbounded)] + [
        _answers(*_at_ends(inputs, *pair)) for pair in pairs
    ]
    assert not any(case.has_range for case in cases)

    result = _answers(*inputs)

    assert result.has_range
    ages = [case.age.normal or 999 for case in cases]
    assert (result.age.normal, result.age.best) == (ages[0], min(ages))
    assert (result.age.worst or 999) == max(ages)
    amounts = [case.withdrawal.normal for case in cases]
    assert result.withdrawal.normal == amounts[0]
    assert result.withdrawal.worst == min(amounts)
    assert result.withdrawal.best == max(amounts)
    assert min(amounts) < amounts[0] < max(amounts)


@pytest.mark.spec("RET-05")
def test_no_age_in_one_case_is_the_worst_case() -> None:
    # 10,000 a month for a single month: with a doubled price level, the
    # savings do not even pay that.
    profile = _profile(end_age=62, average_inflation_rate_upper=0.5)

    age = _answers(profile, [_cash(10_000)], _plan(10_000)).age

    assert (age.normal, age.worst, age.best) == (62, None, 62)


@pytest.mark.parametrize(
    ("overrides", "savings", "age", "monthly"),
    [
        # Retired since 55: 48 withdrawals from today on.
        ({"retirement_age": 55}, 48_000, 60, 1_000),
        # Starting at 60 and 3 months: 45 withdrawals.
        (
            {"current_age_months": 3, "retirement_age": 60},
            45_000,
            60,
            1_000,
        ),
        # The end age is one year away: 12 withdrawals, or 1 at the end age.
        ({"retirement_age": 60, "end_age": 61}, 12_000, 60, 1_000),
        ({"retirement_age": 61, "end_age": 61}, 11_000, 61, 11_000),
    ],
)
@pytest.mark.spec("RET-06")
def test_unusual_ages(
    overrides: dict[str, int], savings: float, age: int, monthly: int
) -> None:
    result = _answers(_profile(**overrides), [_cash(savings)], _plan(1_000))

    assert (result.age.normal, result.withdrawal.normal) == (age, monthly)


@pytest.mark.spec("RET-06")
def test_other_inputs_stay_as_entered() -> None:
    # A pension of 1,000 from 67 stays there: from 66 on, the 12 months before
    # it have to come from savings.
    profile = _profile(current_age_years=65, retirement_age=67, end_age=70)
    inputs = (profile, [_cash(9_600)], _plan(800, pension=1_000))
    before = deepcopy(inputs)

    assert _answers(*inputs).age.normal == 66
    assert inputs == before


@pytest.mark.spec("RET-08")
def test_the_search_pauses_after_every_forecast(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forecasts = 0

    def count(*inputs: Any) -> bool:
        nonlocal forecasts
        forecasts += 1
        return borrows_for_living_costs(*inputs)

    monkeypatch.setattr("finev.retirement.borrows_for_living_costs", count)
    search = search_answers(_profile(), [_cash(20_000)], _plan(1_000))

    for pauses, _ in enumerate(search, start=1):
        assert forecasts == pauses
    assert forecasts > 5


@pytest.mark.parametrize("step", [1, 12])
def test_borrowing_below_one_cent_is_rounding(step: int) -> None:
    profile = _profile(retirement_age=60, end_age=60 + step)
    months = 12 * step
    enough = [_cash(months * 100 - 0.005)]

    assert not borrows_for_living_costs(profile, enough, _plan(100))
    assert borrows_for_living_costs(
        profile, [_cash(months * 100 - 0.02)], _plan(100)
    )
