"""Tests for the worst and best case range of the total."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from finev.forecast import forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.uncertainty import total_range

PROFILE = UserProfile(current_age_years=60, retirement_age=65, end_age=80)
PLAN = WithdrawalPlan(
    monthly_withdrawal=1500.0,
    state_pension=StatePension(current_monthly_amount=500.0),
)


def _etf(**overrides: Any) -> Asset:
    return replace(
        Asset("ETF", AssetType.ETF, 300_000.0, annual_gain_rate=0.06),
        **overrides,
    )


def _total(
    profile: UserProfile, assets: list[Asset], plan: WithdrawalPlan
) -> list[float]:
    return forecast_wealth(profile, assets, plan)["total"].tolist()


def _range(
    profile: UserProfile, assets: list[Asset], plan: WithdrawalPlan
) -> tuple[list[float], list[float]]:
    base = forecast_wealth(profile, assets, plan)
    result = total_range(base, profile, assets, plan)
    assert result is not None
    assert result.index.equals(base.index)
    return result["lower"].tolist(), result["upper"].tolist()


@pytest.mark.spec("RANGE-02", "FCST-01")
def test_single_etf_follows_compound_interest() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=67, end_age=67)
    etf = Asset(
        "ETF",
        AssetType.ETF,
        100_000.0,
        annual_gain_rate=0.06,
        annual_gain_rate_lower=0.04,
        annual_gain_rate_upper=0.08,
    )

    lower, upper = _range(profile, [etf], WithdrawalPlan())

    for years in (1, 10, 27):
        assert lower[years * 12] == pytest.approx(100_000 * 1.04**years)
        assert upper[years * 12] == pytest.approx(100_000 * 1.08**years)


@pytest.mark.spec("RANGE-02")
def test_unfavourable_case_combines_low_returns_and_high_inflation() -> None:
    pension = StatePension(
        current_monthly_amount=500.0,
        adjustment_rate=0.01,
        adjustment_rate_lower=0.0,
        adjustment_rate_upper=0.02,
    )
    profile = replace(
        PROFILE,
        average_inflation_rate=0.02,
        average_inflation_rate_lower=0.01,
        average_inflation_rate_upper=0.03,
    )
    etf = _etf(annual_gain_rate_lower=0.04, annual_gain_rate_upper=0.08)
    plan = replace(PLAN, state_pension=pension)

    lower, upper = _range(profile, [etf], plan)

    def case(gain: float, inflation: float, adjustment: float) -> list[float]:
        return _total(
            replace(PROFILE, average_inflation_rate=inflation),
            [_etf(annual_gain_rate=gain)],
            replace(
                PLAN,
                state_pension=StatePension(
                    current_monthly_amount=500.0, adjustment_rate=adjustment
                ),
            ),
        )

    assert lower == case(0.04, inflation=0.03, adjustment=0.0)
    assert upper == case(0.08, inflation=0.01, adjustment=0.02)


@pytest.mark.parametrize("side", ["lower", "upper"])
@pytest.mark.spec("RANGE-02")
def test_one_sided_bound_leaves_the_other_edge_on_the_base_line(
    side: str,
) -> None:
    rate = {"lower": 0.04, "upper": 0.08}[side]
    etf = _etf(**{f"annual_gain_rate_{side}": rate})

    edges = dict(
        zip(("lower", "upper"), _range(PROFILE, [etf], PLAN), strict=True)
    )

    other = "upper" if side == "lower" else "lower"
    assert edges[other] == _total(PROFILE, [etf], PLAN)
    assert edges[side] == _total(PROFILE, [_etf(annual_gain_rate=rate)], PLAN)


@pytest.mark.parametrize(
    ("side", "opposite"), [("lower", "upper"), ("upper", "lower")]
)
@pytest.mark.spec("RANGE-02")
def test_one_sided_inflation_bound_moves_the_opposite_edge(
    side: str, opposite: str
) -> None:
    rate = {"lower": 0.01, "upper": 0.03}[side]
    profile = replace(PROFILE, **{f"average_inflation_rate_{side}": rate})

    edges = dict(
        zip(("lower", "upper"), _range(profile, [_etf()], PLAN), strict=True)
    )

    assert edges[side] == _total(PROFILE, [_etf()], PLAN)
    assert edges[opposite] == _total(
        replace(PROFILE, average_inflation_rate=rate), [_etf()], PLAN
    )


def test_no_range_and_no_extra_runs_without_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = forecast_wealth(PROFILE, [_etf()], PLAN)
    monkeypatch.setattr("finev.uncertainty.forecast_wealth", None)

    assert total_range(base, PROFILE, [_etf()], PLAN) is None
    assert total_range(base, PROFILE, [_etf()], None) is None


@pytest.mark.parametrize(
    "asset",
    [
        Asset(
            "Off",
            AssetType.ETF,
            9_000.0,
            active=False,
            annual_gain_rate_lower=0.5,
        ),
        Asset(
            "Heirloom",
            AssetType.INHERITANCE,
            0.0,
            annual_gain_rate_lower=0.5,
        ),
    ],
)
def test_bounds_without_effect_are_ignored(asset: Asset) -> None:
    # The bound is above the normal rate, so using it would raise.
    assets = [_etf(), asset]
    base = forecast_wealth(PROFILE, assets, PLAN)
    assert total_range(base, PROFILE, assets, PLAN) is None


@pytest.mark.spec("RANGE-03")
def test_bounds_do_not_change_the_base_forecast() -> None:
    bounded = _etf(annual_gain_rate_lower=0.0, annual_gain_rate_upper=0.1)
    profile = replace(
        PROFILE,
        average_inflation_rate_lower=0.0,
        average_inflation_rate_upper=0.1,
    )
    pd.testing.assert_frame_equal(
        forecast_wealth(profile, [bounded], PLAN),
        forecast_wealth(PROFILE, [_etf()], PLAN),
    )


def test_notgroschen_adaption_rate_is_the_same_in_every_case() -> None:
    buffer_ = Asset(
        "Buffer",
        AssetType.CASH,
        20_000.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.02,
    )
    profile = replace(PROFILE, average_inflation_rate_upper=0.04)

    lower, _ = _range(profile, [_etf(), buffer_], PLAN)

    assert lower == _total(
        replace(PROFILE, average_inflation_rate=0.04), [_etf(), buffer_], PLAN
    )


def test_range_contains_the_base_line_where_a_better_rate_costs_money() -> (
    None
):
    # An inheritance is split across the ETFs by balance. A better rate for
    # the weak ETF makes it attract more of that money, away from the strong
    # ETF, and the favourable run ends below the base forecast.
    weak = Asset(
        "Weak",
        AssetType.ETF,
        1_000.0,
        annual_gain_rate=0.0,
        annual_gain_rate_upper=0.04,
    )
    strong = Asset("Strong", AssetType.ETF, 1_000.0, annual_gain_rate=0.08)
    estate = Asset(
        "Estate",
        AssetType.INHERITANCE,
        0.0,
        inheritance_gross_amount=300_000.0,
        inheritance_age=50,
    )
    profile = UserProfile(current_age_years=30, retirement_age=80, end_age=80)
    assets = [weak, strong, estate]
    base = _total(profile, assets, WithdrawalPlan())
    favourable = _total(
        profile,
        [
            replace(weak, annual_gain_rate=0.04, annual_gain_rate_upper=None),
            *assets[1:],
        ],
        WithdrawalPlan(),
    )
    assert favourable[-1] < base[-1]

    lower, upper = _range(profile, assets, WithdrawalPlan())

    assert upper[-1] == base[-1]
    assert lower[-1] == favourable[-1]
    assert upper[120] == favourable[120] > base[120] == lower[120]


@pytest.mark.spec("RANGE-05")
def test_income_range_covers_both_inflation_ends() -> None:
    # Before retirement the income is saved, so low inflation is worse there.
    profile = UserProfile(
        current_age_years=50,
        retirement_age=67,
        end_age=70,
        average_inflation_rate=0.02,
        average_inflation_rate_lower=0.0,
        average_inflation_rate_upper=0.05,
    )
    etf = _etf(
        current_value=10_000.0,
        annual_gain_rate_lower=0.04,
        annual_gain_rate_upper=0.08,
    )
    job = Asset(
        "Job",
        AssetType.PART_TIME_INCOME,
        0.0,
        job_monthly_income=2_000.0,
        job_start_age=50,
        job_end_age=70,
    )
    plan = WithdrawalPlan(monthly_withdrawal=1_500.0)

    def case(gain: float, inflation: float, *more: Asset) -> list[float]:
        return _total(
            UserProfile(
                current_age_years=50,
                retirement_age=67,
                end_age=70,
                average_inflation_rate=inflation,
            ),
            [_etf(current_value=10_000.0, annual_gain_rate=gain), *more],
            plan,
        )

    lower, upper = _range(profile, [etf, job], plan)

    assert lower[-1] == case(0.04, 0.0, job)[-1] < case(0.04, 0.05, job)[-1]
    assert upper[-1] == case(0.08, 0.05, job)[-1] > case(0.08, 0.0, job)[-1]

    # Without a paid income only the two usual cases count.
    for idle in (
        replace(job, active=False),
        replace(job, job_monthly_income=0.0),
    ):
        lower, upper = _range(profile, [etf, idle], plan)
        assert (lower, upper) == _range(profile, [etf], plan)
        assert lower[-1] == case(0.04, 0.05)[-1]
        assert upper[-1] == case(0.08, 0.0)[-1]


def test_range_follows_depot_contributions_after_retirement() -> None:
    plan = WithdrawalPlan(monthly_withdrawal=1_000.0)
    etf = _etf(annual_gain_rate_lower=0.02, annual_gain_rate_upper=0.08)
    depot = Asset(
        "Depot",
        AssetType.ALTERSVORSORGEDEPOT,
        10_000.0,
        annual_gain_rate=0.05,
        annual_gain_rate_lower=0.01,
        annual_gain_rate_upper=0.07,
        monthly_contribution=150.0,
        avd_payout_start_age=70,
        avd_payout_end_age=85,
        avd_contribute_after_retirement=True,
    )
    off = replace(depot, avd_contribute_after_retirement=False)

    lower, upper = _range(PROFILE, [etf, depot], plan)

    base = _total(PROFILE, [etf, depot], plan)
    assert all(
        low <= total <= high
        for low, total, high in zip(lower, base, upper, strict=True)
    )
    # Both edges pay in after retirement as well.
    for edge, etf_rate, depot_rate in (
        (lower, 0.02, 0.01),
        (upper, 0.08, 0.07),
    ):
        case = [
            _etf(annual_gain_rate=etf_rate),
            replace(
                depot,
                annual_gain_rate=depot_rate,
                annual_gain_rate_lower=None,
                annual_gain_rate_upper=None,
            ),
        ]
        assert edge == _total(PROFILE, case, plan)
    assert (lower, upper) != _range(PROFILE, [etf, off], plan)


@pytest.mark.spec("RANGE-02")
def test_base_line_is_always_inside_the_range() -> None:
    rng = random.Random(1)
    for _ in range(150):
        profile, assets, plan = _random_case(rng)
        base = forecast_wealth(profile, assets, plan)
        band = total_range(base, profile, assets, plan)
        assert band is not None
        assert band.notna().all(axis=None)
        assert (band["lower"] <= base["total"]).all()
        assert (band["upper"] >= base["total"]).all()


def _random_case(
    rng: random.Random,
) -> tuple[UserProfile, list[Asset], WithdrawalPlan]:
    """Draw a scenario that mixes every asset type with bounded rates."""

    def bounds(name: str, rate: float) -> dict[str, float]:
        return {
            name: rate,
            f"{name}_lower": rate - rng.choice([0.0, 0.005, 0.04]),
            f"{name}_upper": rate + rng.choice([0.0, 0.005, 0.04]),
        }

    def gain() -> dict[str, float]:
        return bounds("annual_gain_rate", rng.uniform(-0.02, 0.08))

    age = rng.randint(25, 75)
    retirement = rng.randint(60, 70)
    profile = UserProfile(
        current_age_years=age,
        current_age_months=rng.randint(0, 11),
        retirement_age=retirement,
        end_age=max(age, retirement) + rng.randint(5, 25),
        debt_interest_rate=rng.choice([0.0, 0.08]),
        **bounds("average_inflation_rate", rng.uniform(0.0, 0.04)),
    )
    assets = [
        Asset(
            f"ETF {number}",
            AssetType.ETF,
            rng.uniform(0, 200_000),
            initial_cost_basis=rng.uniform(0, 100_000),
            monthly_contribution=rng.uniform(0, 600),
            **gain(),
        )
        for number in range(2)
    ]
    assets += [
        Asset("Cash", AssetType.CASH, rng.uniform(0, 50_000), **gain()),
        Asset(
            "Buffer",
            AssetType.CASH,
            rng.uniform(0, 30_000),
            notgroschen=True,
            notgroschen_keep_inflation=rng.random() < 0.5,
            notgroschen_inflation_rate=0.03,
            **gain(),
        ),
        Asset(
            "bAV",
            AssetType.BAV,
            rng.uniform(0, 80_000),
            bav_strategy=rng.choice(list(BAVStrategy)),
            bav_retirement_age=rng.randint(60, 70),
            **gain(),
        ),
        Asset(
            "Depot",
            AssetType.ALTERSVORSORGEDEPOT,
            rng.uniform(0, 80_000),
            active=rng.random() < 0.7,
            monthly_contribution=rng.uniform(0, 570),
            monthly_contribution_growth_rate=0.05,
            avd_marginal_tax_rate=0.42,
            avd_contribute_after_retirement=rng.random() < 0.5,
            avd_payout_option=rng.choice(list(DepotPayoutOption)),
            avd_payout_end_age=101,
            **gain(),
        ),
        Asset(
            "House",
            AssetType.INVESTMENT,
            0.0,
            investment_kind=rng.choice(list(InvestmentKind)),
            investment_amount=rng.uniform(0, 200_000),
            investment_age=age + rng.randint(1, 10),
            investment_monthly_payment=900.0,
        ),
        Asset(
            "Estate",
            AssetType.INHERITANCE,
            0.0,
            inheritance_gross_amount=rng.choice([0.0, 150_000.0]),
            inheritance_age=age + rng.randint(1, 20),
        ),
        Asset(
            "Job",
            AssetType.PART_TIME_INCOME,
            0.0,
            active=rng.random() < 0.7,
            job_monthly_income=rng.uniform(0, 3_000),
            job_start_age=age + rng.randint(-2, 10),
            job_end_age=age + rng.randint(11, 25),
        ),
    ]
    plan = WithdrawalPlan(
        monthly_withdrawal=rng.uniform(0, 5_000),
        state_pension=StatePension(
            current_monthly_amount=rng.uniform(0, 1_500),
            start_age=rng.randint(63, 67),
            **bounds("adjustment_rate", rng.uniform(-0.01, 0.03)),
        ),
    )
    return profile, assets, plan
