"""Tests for the scenario of the total."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from finev.forecast import (
    explain_forecast,
    forecast_wealth,
    price_levels,
)
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
    with_scenario,
)
from finev.uncertainty import (
    scenario_inputs,
    scenario_price_levels,
    scenario_total,
)

pytestmark = pytest.mark.usefixtures("no_charges")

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


def _scenario(
    profile: UserProfile, assets: list[Asset], plan: WithdrawalPlan
) -> list[float]:
    total = scenario_total(profile, assets, plan)
    assert total is not None
    assert total.index.equals(forecast_wealth(profile, assets, plan).index)
    return total.tolist()


@pytest.mark.spec("SCEN-02", "FCST-01")
def test_single_etf_follows_compound_interest_at_the_scenario_rate() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=67, end_age=67)
    etf = Asset(
        "ETF",
        AssetType.ETF,
        100_000.0,
        annual_gain_rate=0.06,
        scenario={"annual_gain_rate": 0.09},
    )

    scenario = _scenario(profile, [etf], WithdrawalPlan())

    for years in (1, 10, 27):
        assert scenario[years * 12] == pytest.approx(100_000 * 1.09**years)


@pytest.mark.spec("SCEN-02")
def test_scenario_uses_every_scenario_value_at_once() -> None:
    pension = StatePension(
        current_monthly_amount=500.0,
        adjustment_rate=0.01,
        scenario={"adjustment_rate": 0.005, "start_age": 63},
    )
    profile = replace(
        PROFILE,
        average_inflation_rate=0.02,
        scenario={"average_inflation_rate": 0.03, "retirement_age": 62},
    )
    cash = Asset(
        "Cash", AssetType.CASH, 20_000.0, scenario={"current_value": 5_000.0}
    )
    etf = _etf(scenario={"annual_gain_rate": 0.045})
    plan = replace(
        PLAN, state_pension=pension, scenario={"monthly_withdrawal": 900.0}
    )

    scenario = _scenario(profile, [etf, cash], plan)

    expected = _total(
        replace(PROFILE, average_inflation_rate=0.03, retirement_age=62),
        [_etf(annual_gain_rate=0.045), replace(cash, current_value=5_000.0)],
        WithdrawalPlan(
            monthly_withdrawal=900.0,
            state_pension=StatePension(
                current_monthly_amount=500.0,
                adjustment_rate=0.005,
                start_age=63,
            ),
        ),
    )
    assert scenario == pytest.approx(expected)


@pytest.mark.spec("SCEN-02")
def test_no_scenario_and_no_extra_run_without_an_effect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("finev.uncertainty.forecast_wealth", None)
    no_effect = [
        _etf(),
        _etf(name="Same", scenario={"annual_gain_rate": 0.06}),
        _etf(name="Off", active=False, scenario={"annual_gain_rate": 0.5}),
    ]

    assert scenario_total(PROFILE, [_etf()], PLAN) is None
    assert scenario_total(PROFILE, [_etf()], None) is None
    assert scenario_total(PROFILE, no_effect, PLAN) is None
    assert scenario_inputs(PROFILE, no_effect, PLAN) is None


@pytest.mark.spec("SCEN-02")
def test_scenario_inputs_carry_no_scenario_values() -> None:
    profile = replace(PROFILE, scenario={"average_inflation_rate": 0.03})
    inputs = scenario_inputs(
        profile, [_etf(scenario={"annual_gain_rate": 0.12})], PLAN
    )

    assert inputs is not None
    scenario_profile, (etf,), plan = inputs
    assert scenario_profile.average_inflation_rate == pytest.approx(0.03)
    assert scenario_profile.scenario == {}
    assert etf.annual_gain_rate == pytest.approx(0.12)
    assert etf.scenario == {}
    assert plan == PLAN


@pytest.mark.spec("SCEN-03")
def test_scenario_values_do_not_change_the_forecast() -> None:
    profile = replace(PROFILE, scenario={"average_inflation_rate": 0.04})
    pension = StatePension(
        current_monthly_amount=500.0, scenario={"adjustment_rate": 0.0}
    )
    pd.testing.assert_frame_equal(
        forecast_wealth(
            profile,
            [_etf(scenario={"annual_gain_rate": 0.09})],
            replace(
                PLAN,
                state_pension=pension,
                scenario={"monthly_withdrawal": 100.0},
            ),
        ),
        forecast_wealth(
            PROFILE,
            [_etf()],
            replace(PLAN, state_pension=replace(pension, scenario={})),
        ),
    )


def test_notgroschen_adaption_rate_keeps_its_entered_value() -> None:
    buffer_ = Asset(
        "Buffer",
        AssetType.CASH,
        20_000.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.03,
    )
    profile = replace(PROFILE, scenario={"average_inflation_rate": 0.04})

    inputs = scenario_inputs(profile, [_etf(), buffer_], PLAN)

    assert inputs is not None
    assert inputs[1][1].notgroschen_inflation_rate == 0.03


@pytest.mark.spec("SCEN-02")
def test_random_plans_match_a_run_with_the_scenario_values() -> None:
    rng = random.Random(1)
    for _ in range(40):
        profile, assets, plan = _random_case(rng)
        scenario = scenario_total(profile, assets, plan)
        assert scenario is not None
        assert scenario.notna().all()
        expected = forecast_wealth(
            with_scenario(profile),
            [
                with_scenario(asset)
                if asset.active
                else replace(asset, scenario={})
                for asset in assets
            ],
            with_scenario(plan),
        )["total"]
        assert scenario.tolist() == pytest.approx(expected.tolist())


def _random_case(
    rng: random.Random,
) -> tuple[UserProfile, list[Asset], WithdrawalPlan]:
    """Draw a plan that mixes every asset type with moved sliders."""

    def gain() -> dict[str, Any]:
        rate = rng.uniform(-0.02, 0.08)
        return {
            "annual_gain_rate": rate,
            "scenario": {"annual_gain_rate": rate + rng.uniform(-0.05, 0.05)},
        }

    age = rng.randint(25, 75)
    retirement = rng.randint(60, 70)
    profile = UserProfile(
        current_age_years=age,
        current_age_months=rng.randint(0, 11),
        retirement_age=retirement,
        end_age=max(age, retirement) + rng.randint(5, 25),
        debt_interest_rate=rng.choice([0.0, 0.08]),
        average_inflation_rate=rng.uniform(0.005, 0.04),
        scenario={
            "average_inflation_rate": rng.uniform(0.0, 0.06),
            "retirement_age": retirement + rng.randint(-3, 3),
        },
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
            notgroschen_target=rng.uniform(0, 30_000),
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
            bav_payout_end_age=rng.randint(71, 95),
            **gain(),
        ),
        Asset(
            "Depot",
            AssetType.ALTERSVORSORGEDEPOT,
            rng.uniform(0, 80_000),
            active=rng.random() < 0.7,
            monthly_contribution=rng.uniform(0, 570),
            monthly_contribution_growth_rate=0.05,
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
            job_gross_monthly_income=rng.uniform(0, 3_000),
            job_start_age=age + rng.randint(-2, 10),
            job_end_age=age + rng.randint(11, 25),
            scenario={"job_gross_monthly_income": rng.uniform(0, 3_000)},
        ),
    ]
    plan = WithdrawalPlan(
        monthly_withdrawal=rng.uniform(0, 5_000),
        state_pension=StatePension(
            current_monthly_amount=rng.uniform(0, 1_500),
            start_age=rng.randint(63, 67),
            adjustment_rate=rng.uniform(0.005, 0.03),
            annual_income=45_000,
            scenario={
                "adjustment_rate": rng.uniform(0.0, 0.04),
                "start_age": rng.randint(63, 67),
            },
        ),
        scenario={"monthly_withdrawal": rng.uniform(0, 5_000)},
    )
    return profile, assets, plan


@pytest.mark.spec("SCEN-12")
def test_each_case_has_the_price_level_of_its_inflation_rate() -> None:
    profile = UserProfile(
        current_age_years=60,
        retirement_age=62,
        end_age=65,
        average_inflation_rate=0.10,
        scenario={"average_inflation_rate": 0.20},
    )
    months = pd.Series([0, 12, 24])

    assert price_levels(profile, months).tolist() == pytest.approx(
        [1.0, 1.1, 1.21]
    )
    assert scenario_price_levels(profile, months).tolist() == pytest.approx(
        [1.0, 1.2, 1.44]
    )
    # The engine books its amounts at the same price levels.
    cashflow = explain_forecast(profile, [_etf()]).cashflow
    assert price_levels(profile, cashflow["month_index"]).tolist() == (
        cashflow["price_level"].tolist()
    )
