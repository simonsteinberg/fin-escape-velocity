"""Tests for the scenario of the total."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from finev.forecast import forecast_wealth, scenario_rate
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
from finev.uncertainty import scenario_inputs, scenario_total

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


@pytest.mark.parametrize(
    ("rate", "slider", "expected"),
    [(0.06, 0.5, 0.09), (0.06, -1.0, 0.0), (-0.02, 0.5, -0.03)],
)
def test_scenario_rate_scales_the_rate(
    rate: float, slider: float, expected: float
) -> None:
    assert scenario_rate(rate, slider) == pytest.approx(expected)


@pytest.mark.spec("SCEN-02", "FCST-01")
def test_single_etf_follows_compound_interest_at_the_scenario_rate() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=67, end_age=67)
    etf = Asset(
        "ETF",
        AssetType.ETF,
        100_000.0,
        annual_gain_rate=0.06,
        annual_gain_rate_slider=0.5,
    )

    scenario = _scenario(profile, [etf], WithdrawalPlan())

    for years in (1, 10, 27):
        assert scenario[years * 12] == pytest.approx(100_000 * 1.09**years)


@pytest.mark.spec("SCEN-02")
def test_scenario_moves_every_rate_at_once() -> None:
    pension = StatePension(
        current_monthly_amount=500.0,
        adjustment_rate=0.01,
        adjustment_rate_slider=-0.5,
    )
    profile = replace(
        PROFILE,
        average_inflation_rate=0.02,
        average_inflation_rate_slider=0.5,
    )
    # Without an own rate, the type default of Cash is scaled.
    cash = Asset("Cash", AssetType.CASH, 20_000.0, annual_gain_rate_slider=1)
    etf = _etf(annual_gain_rate_slider=-0.25)
    plan = replace(PLAN, state_pension=pension)

    scenario = _scenario(profile, [etf, cash], plan)

    expected = _total(
        replace(PROFILE, average_inflation_rate=0.03),
        [
            _etf(annual_gain_rate=0.045),
            replace(
                cash,
                annual_gain_rate=2 * cash.effective_annual_gain_rate(),
                annual_gain_rate_slider=0.0,
            ),
        ],
        replace(
            PLAN,
            state_pension=StatePension(
                current_monthly_amount=500.0, adjustment_rate=0.005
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
        _etf(name="Zero", annual_gain_rate=0.0, annual_gain_rate_slider=1),
        _etf(name="Off", active=False, annual_gain_rate_slider=0.5),
        Asset(
            "Heirloom", AssetType.INHERITANCE, 0.0, annual_gain_rate_slider=1
        ),
    ]

    assert scenario_total(PROFILE, [_etf()], PLAN) is None
    assert scenario_total(PROFILE, [_etf()], None) is None
    assert scenario_total(PROFILE, no_effect, PLAN) is None
    assert scenario_inputs(PROFILE, no_effect, PLAN) is None


@pytest.mark.spec("SCEN-02")
def test_scenario_inputs_carry_no_slider() -> None:
    profile = replace(PROFILE, average_inflation_rate_slider=0.5)
    inputs = scenario_inputs(profile, [_etf(annual_gain_rate_slider=1)], PLAN)

    assert inputs is not None
    scenario_profile, (etf,), plan = inputs
    assert scenario_profile.average_inflation_rate == pytest.approx(0.03)
    assert scenario_profile.average_inflation_rate_slider == 0
    assert etf.annual_gain_rate == pytest.approx(0.12)
    assert etf.annual_gain_rate_slider == 0
    assert plan == PLAN


@pytest.mark.spec("SCEN-03")
def test_sliders_do_not_change_the_forecast() -> None:
    profile = replace(PROFILE, average_inflation_rate_slider=0.8)
    pension = StatePension(
        current_monthly_amount=500.0, adjustment_rate_slider=-0.4
    )
    pd.testing.assert_frame_equal(
        forecast_wealth(
            profile,
            [_etf(annual_gain_rate_slider=0.5)],
            replace(PLAN, state_pension=pension),
        ),
        forecast_wealth(
            PROFILE,
            [_etf()],
            replace(
                PLAN, state_pension=replace(pension, adjustment_rate_slider=0)
            ),
        ),
    )


def test_notgroschen_adaption_rate_is_not_scaled() -> None:
    buffer_ = Asset(
        "Buffer",
        AssetType.CASH,
        20_000.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.03,
    )
    profile = replace(PROFILE, average_inflation_rate_slider=1.0)

    inputs = scenario_inputs(profile, [_etf(), buffer_], PLAN)

    assert inputs is not None
    assert inputs[1][1].notgroschen_inflation_rate == 0.03


@pytest.mark.spec("SCEN-02")
def test_random_plans_match_a_run_with_the_scenario_rates() -> None:
    rng = random.Random(1)
    for _ in range(40):
        profile, assets, plan = _random_case(rng)
        scenario = scenario_total(profile, assets, plan)
        assert scenario is not None
        assert scenario.notna().all()
        pension = plan.state_pension
        assert pension is not None
        expected = forecast_wealth(
            replace(
                profile,
                average_inflation_rate=scenario_rate(
                    profile.average_inflation_rate,
                    profile.average_inflation_rate_slider,
                ),
                average_inflation_rate_slider=0.0,
            ),
            [
                replace(
                    asset,
                    annual_gain_rate=scenario_rate(
                        asset.effective_annual_gain_rate(),
                        asset.annual_gain_rate_slider,
                    ),
                    annual_gain_rate_slider=0.0,
                )
                if asset.active and asset.annual_gain_rate is not None
                else replace(asset, annual_gain_rate_slider=0.0)
                for asset in assets
            ],
            replace(
                plan,
                state_pension=replace(
                    pension,
                    adjustment_rate=scenario_rate(
                        pension.adjustment_rate,
                        pension.adjustment_rate_slider,
                    ),
                    adjustment_rate_slider=0.0,
                ),
            ),
        )["total"]
        assert scenario.tolist() == pytest.approx(expected.tolist())


def _random_case(
    rng: random.Random,
) -> tuple[UserProfile, list[Asset], WithdrawalPlan]:
    """Draw a plan that mixes every asset type with moved sliders."""

    def slider() -> float:
        return rng.choice([-1.0, -0.5, 0.25, 1.0])

    def gain() -> dict[str, float]:
        return {
            "annual_gain_rate": rng.uniform(-0.02, 0.08),
            "annual_gain_rate_slider": slider(),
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
        average_inflation_rate_slider=slider(),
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
            adjustment_rate=rng.uniform(0.005, 0.03),
            adjustment_rate_slider=slider(),
        ),
    )
    return profile, assets, plan
