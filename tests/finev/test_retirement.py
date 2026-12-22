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
from conftest import config_without_charges
from test_uncertainty import _random_case

from finev.forecast import (
    _simulate,
    _withdrawable_balances,
    borrows_for_living_costs,
    forecast_wealth,
)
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
from finev.uncertainty import without_scenario


@pytest.fixture(autouse=True)
def _charges(request: pytest.FixtureRequest) -> None:
    """Leave tax and insurance out, unless a test uses ``real_charges``."""
    if "real_charges" not in request.fixturenames:
        request.getfixturevalue("no_charges")


@pytest.fixture(params=[False, True], ids=["plain", "charged"])
def real_charges(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> bool:
    """Run a test without and with income tax and contributions."""
    if not request.param:
        config = config_without_charges()
        monkeypatch.setattr("finev.forecast.get_config", lambda: config)
    return bool(request.param)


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


def _notgroschen(
    contribution: float, amount: float, gain: float = 0.0
) -> Asset:
    return replace(
        _cash(0, contribution),
        name="Notgroschen",
        annual_gain_rate=gain,
        notgroschen=True,
        notgroschen_target=amount,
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

    assert (age.entered, age.scenario) == (expected, None)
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
        assert result.withdrawal.entered == expected


@pytest.mark.spec("RET-02")
def test_highest_withdrawal_is_in_todays_money() -> None:
    # Withdrawals rise by 10% a year, so the same savings pay less than the
    # 480 a month without inflation, and the first withdrawal is higher.
    profile = _profile(average_inflation_rate=0.1)
    assets = [_cash(12_000)]

    highest = _answers(profile, assets, _plan(0)).withdrawal.entered

    assert highest == 360
    first = forecast_wealth(profile, assets, _plan(highest))["net_cashflow"]
    assert -first[24] == pytest.approx(360 * 1.1**2)


@pytest.mark.spec("RET-02")
def test_a_withdrawal_without_an_upper_limit_stops_at_the_cap() -> None:
    result = _answers(_profile(), [_cash(1e12)], _plan(1_000))
    assert result.withdrawal.entered == WITHDRAWAL_LIMIT


@pytest.mark.spec("RET-03")
def test_debt_from_a_purchase_is_not_borrowing_for_living_costs() -> None:
    # The pension pays the living costs and the house is bought on credit:
    # the total is negative, but nothing is borrowed to live on.
    profile = _profile(current_age_years=67, retirement_age=67, end_age=70)
    inputs = (profile, [_house(20_000, 68)], _plan(800, pension=1_000))

    assert forecast_wealth(*inputs)["total"].min() < -10_000
    assert _answers(*inputs).age.entered == 67


@pytest.mark.spec("RET-03")
def test_a_purchase_counts_once_it_takes_the_money_to_live_on() -> None:
    # 48,000 last from 60 to 64. The house takes 10,000 of it.
    with_house = [_cash(48_000), _house(10_000, 61)]

    assert (
        _answers(_profile(), [_cash(48_000)], _plan(1_000)).age.entered == 60
    )
    assert _answers(_profile(), with_house, _plan(1_000)).age.entered == 61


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
    assert _answers(*inputs).age.entered == 63


@pytest.mark.spec("RET-04")
def test_a_later_age_can_fail_again() -> None:
    # 5,000 pay 48 withdrawals of 100 and never cover a refill of 5,000. A
    # year of work adds enough for one, and it leaves too little to live on.
    etf = replace(_etf(5_000), monthly_contribution=100.0)
    inputs = (_profile(), [etf, _notgroschen(5_000, 900_000)], _plan(100))

    assert [_works(inputs, age, 100) for age in range(60, 65)] == [
        True,
        False,
        False,
        True,
        True,
    ]
    age = _answers(*inputs).age
    assert (age.entered, age.fails_again_at) == (60, 61)


def _etf(value: float) -> Asset:
    return replace(_cash(value), name="ETF", asset_type=AssetType.ETF)


def _highest_by_trying(inputs: Inputs, limit: int) -> int:
    age = inputs[0].retirement_age
    # Insurance without any income can be unpayable even at zero.
    return max(
        (a for a in range(0, limit, 10) if _works(inputs, age, a)), default=0
    )


@pytest.mark.spec("RET-04")
def test_a_skipped_refill_can_make_a_higher_withdrawal_work() -> None:
    # Each refill of 2,000 moves ETF money into the protected amount. The
    # higher withdrawal soon leaves less than 2,000, so fewer refills run.
    buffer = _notgroschen(2_000, 50_000)
    profile = _profile(retirement_age=60, end_age=62)
    inputs = (profile, [_etf(19_000), buffer], _plan(0))

    assert [_works(inputs, 60, amount) for amount in (40, 50, 120, 130)] == [
        True,
        False,
        True,
        False,
    ]
    assert _answers(*inputs).withdrawal.entered == 120


@pytest.mark.spec("RET-04")
def test_a_refill_into_a_better_paid_buffer_can_raise_the_answer() -> None:
    # The ETF earns nothing. The refilled buffer earns 10% a year, and what
    # it holds above its amount pays for the living costs.
    buffer = _notgroschen(50_000, 50_000, gain=0.1)
    profile = _profile(retirement_age=60, end_age=90)
    inputs = (profile, [_etf(100_000), buffer], _plan(0))
    unfilled = replace(buffer, monthly_contribution=0.0)

    answer = _answers(*inputs).withdrawal.entered

    assert answer == _highest_by_trying(inputs, answer + 500)
    without_refill = (profile, [_etf(100_000), unfilled], _plan(0))
    assert answer > _answers(*without_refill).withdrawal.entered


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

    assert result.withdrawal.entered == expected


def _random_inputs(rng: random.Random) -> Inputs:
    """Draw a short plan, so that every age and amount can be tried."""
    profile, assets, plan = without_scenario(*_random_case(rng))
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
@pytest.mark.usefixtures("real_charges")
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
        assert result.age.entered == earliest
        failing_later = [
            age
            for age, ok in zip(ages, works, strict=True)
            if not ok and earliest is not None and age > earliest
        ]
        assert result.age.fails_again_at == min(failing_later, default=None)

        highest = result.withdrawal.entered
        assert highest == _highest_by_trying(inputs, highest + 500)
        found.add(earliest)
    assert len(found) > 3


def _with_amount(inputs: Inputs, rng: random.Random) -> Inputs:
    """Give the Notgroschen of a random plan an amount and refills."""
    profile, assets, plan = inputs
    changes = {
        "notgroschen_target": rng.uniform(1_000, 40_000),
        "monthly_contribution": rng.choice([0.0, 300.0, 2_000.0]),
    }
    return (
        profile,
        [
            replace(asset, **changes) if asset.notgroschen else asset
            for asset in assets
        ],
        plan,
    )


@pytest.mark.spec("RET-04")
@pytest.mark.usefixtures("real_charges")
def test_withdrawal_matches_trying_everything_with_refills() -> None:
    rng = random.Random(5)
    for _ in range(8):
        inputs = _with_amount(_random_inputs(rng), rng)
        highest = _answers(*inputs).withdrawal.entered
        assert highest == _highest_by_trying(inputs, highest + 500)


def _free_money(inputs: Inputs, monthly: float) -> list[tuple[float, float]]:
    """Return the money to live on and the borrowed costs of each month."""
    profile, assets, plan = inputs
    return [
        (
            sum(_withdrawable_balances(params, state, age).values())
            - state.debt,
            state.borrowed_living_costs,
        )
        for params, state, age in _simulate(
            profile,
            assets,
            replace(plan, monthly_withdrawal=monthly),
            top_up_notgroschen=False,
        )
    ]


@pytest.mark.spec("RET-02")
@pytest.mark.usefixtures("real_charges")
def test_spending_more_never_leaves_more_without_refills() -> None:
    """The assumption of the bisection, for plans with a single ETF."""
    rng = random.Random(17)
    months = 0
    for _ in range(40):
        profile, assets, plan = _random_inputs(rng)
        assets = [asset for asset in assets if asset.name != "ETF 1"]
        monthly = rng.uniform(0, 3_000)
        more = monthly + rng.choice([10, 100])
        inputs = (profile, assets, plan)
        for (less_spent, _), (more_spent, borrowed) in zip(
            _free_money(inputs, monthly),
            _free_money(inputs, more),
            strict=True,
        ):
            if borrowed > 0.01:
                break
            assert more_spent <= less_spent + 0.01
            months += 1
    assert months > 2_000


@pytest.mark.spec("RET-02")
def test_known_exception_with_two_different_etfs() -> None:
    """A higher amount can work, but the shown amount still works."""

    def etf(name: str, value: float, gain: float) -> Asset:
        return Asset(name, AssetType.ETF, value, annual_gain_rate=gain)

    def job(gross: float, start: int, end: int) -> Asset:
        return Asset(
            f"Job {start}",
            AssetType.PART_TIME_INCOME,
            0.0,
            job_gross_monthly_income=gross,
            job_start_age=start,
            job_end_age=end,
        )

    inputs = (
        _profile(retirement_age=60, end_age=70),
        [
            etf("Slow", 3_000, 0.0),
            etf("Fast", 0, 0.3),
            job(1_000, 60, 65),
            job(500, 65, 70),
            _house(4_000, 61),
            Asset(
                "Estate",
                AssetType.INHERITANCE,
                0.0,
                inheritance_gross_amount=10_000,
                inheritance_age=62,
            ),
        ],
        _plan(0),
    )
    assert _answers(*inputs).withdrawal.entered == 810
    assert _works(inputs, 60, 810)
    assert not any(_works(inputs, 60, m) for m in range(820, 920, 10))
    assert _works(inputs, 60, 920)


@pytest.mark.spec("RET-09")
def test_scenario_answers_use_the_scenario_values() -> None:
    profile = _profile(
        retirement_age=63,
        end_age=75,
        average_inflation_rate=0.02,
        scenario={"average_inflation_rate": 0.04},
    )
    etf = Asset(
        "ETF",
        AssetType.ETF,
        60_000.0,
        monthly_contribution=500.0,
        annual_gain_rate=0.04,
        scenario={"annual_gain_rate": 0.02},
    )
    inputs = (profile, [etf], _plan(1_200))
    entered = (
        replace(profile, scenario={}),
        [replace(etf, scenario={})],
        inputs[2],
    )
    scenario = (
        replace(entered[0], average_inflation_rate=0.04),
        [replace(entered[1][0], annual_gain_rate=0.02)],
        inputs[2],
    )
    plain, worse = _answers(*entered), _answers(*scenario)
    assert not plain.has_scenario
    assert (plain.age.scenario, plain.withdrawal.scenario) == (None, None)

    result = _answers(*inputs)

    assert result.has_scenario
    assert result.age.entered == plain.age.entered
    assert result.age.scenario == worse.age.entered
    assert result.age.fails_again_at == plain.age.fails_again_at
    assert result.withdrawal.entered == plain.withdrawal.entered
    assert result.withdrawal.scenario == worse.withdrawal.entered
    assert result.withdrawal.scenario < result.withdrawal.entered


@pytest.mark.spec("RET-09")
def test_no_age_in_one_of_the_two() -> None:
    # 10,000 a month for a single month at 62. At 20% inflation the price
    # level is 1.44 by then, at 40% it is 1.96.
    higher = _profile(
        end_age=62,
        average_inflation_rate=0.2,
        scenario={"average_inflation_rate": 0.4},
    )
    lower = replace(higher, scenario={"average_inflation_rate": 0.0})

    age = _answers(higher, [_cash(15_000)], _plan(10_000)).age
    assert (age.entered, age.scenario) == (62, None)
    age = _answers(lower, [_cash(10_000)], _plan(10_000)).age
    assert (age.entered, age.scenario) == (None, 62)


@pytest.mark.spec("SCEN-10")
def test_each_search_drops_the_scenario_of_its_own_value() -> None:
    profile = _profile(retirement_age=63, end_age=75)
    cash = [_cash(150_000)]
    plan = _plan(1_200)
    plain = _answers(profile, cash, plan)
    later = _answers(replace(profile, retirement_age=70), cash, plan)
    lower = _answers(profile, cash, _plan(600))

    moved_age = _answers(
        replace(profile, scenario={"retirement_age": 70}), cash, plan
    )
    moved_amount = _answers(
        profile, cash, replace(plan, scenario={"monthly_withdrawal": 600.0})
    )

    assert moved_age.has_scenario
    # The age search ignores the scenario retirement age; the withdrawal
    # search uses it.
    assert moved_age.age.scenario == plain.age.entered
    assert moved_age.withdrawal.scenario == later.withdrawal.entered
    assert moved_age.withdrawal.scenario != plain.withdrawal.entered
    # The withdrawal search ignores the scenario withdrawal; the age search
    # uses it.
    assert moved_amount.withdrawal.scenario == plain.withdrawal.entered
    assert moved_amount.age.scenario == lower.age.entered
    assert moved_amount.age.scenario != plain.age.entered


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

    assert (result.age.entered, result.withdrawal.entered) == (age, monthly)


@pytest.mark.spec("RET-06")
def test_other_inputs_stay_as_entered() -> None:
    # A pension of 1,000 from 67 stays there: from 66 on, the 12 months before
    # it have to come from savings.
    profile = _profile(current_age_years=65, retirement_age=67, end_age=70)
    inputs = (profile, [_cash(9_600)], _plan(800, pension=1_000))
    before = deepcopy(inputs)

    assert _answers(*inputs).age.entered == 66
    assert inputs == before


@pytest.mark.spec("RET-08")
def test_the_search_pauses_after_every_forecast(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forecasts = 0

    def count(*inputs: Any, **options: Any) -> bool:
        nonlocal forecasts
        forecasts += 1
        return borrows_for_living_costs(*inputs, **options)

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
