"""Forecast tests for the Altersvorsorgedepot."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from finev.config import get_config
from finev.forecast import forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    DepotPayoutOption,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)

NAME = "AVD"


def _depot(**overrides: Any) -> Asset:
    fields: dict[str, Any] = {
        "name": NAME,
        "asset_type": AssetType.ALTERSVORSORGEDEPOT,
        "current_value": 0.0,
        "annual_gain_rate": 0.0,
        "avd_payout_tax_rate": 0.0,
        "avd_lump_sum_tax_rate": 0.0,
    }
    return Asset(**(fields | overrides))


def _cash(value: float = 0.0, name: str = "Cash", **overrides: Any) -> Asset:
    fields: dict[str, Any] = {"annual_gain_rate": 0.0}
    return Asset(
        name=name,
        asset_type=AssetType.CASH,
        current_value=value,
        **(fields | overrides),
    )


def _profile(age: int, **overrides: Any) -> UserProfile:
    return UserProfile(
        **(
            {
                "current_age_years": age,
                "retirement_age": 67,
                "end_age": 90,
                "average_inflation_rate": 0.0,
                "debt_interest_rate": 0.0,
            }
            | overrides
        )
    )


def _at(df: pd.DataFrame, age: int, month: int = 0) -> pd.Series:
    row = df[(df["age_years"] == age) & (df["age_months"] == month)]
    return row.iloc[0]


@pytest.mark.spec("AVD-01", "AVD-03")
def test_allowance_is_credited_once_a_year() -> None:
    df = forecast_wealth(
        _profile(40), [_depot(monthly_contribution=150), _cash()]
    )

    assert df[NAME].iloc[11] == pytest.approx(11 * 150)
    assert df[NAME].iloc[12] == pytest.approx(1_800 + 540)
    assert df[NAME].iloc[13] == pytest.approx(2_340 + 150)
    assert df[NAME].iloc[24] == pytest.approx(2 * 2_340)


@pytest.mark.spec("AVD-03")
def test_child_allowance_ends_with_the_child_benefit() -> None:
    df = forecast_wealth(
        _profile(40),
        [
            _depot(
                monthly_contribution=150,
                avd_children=2,
                avd_child_benefit_end_age=41,
            ),
            _cash(),
        ],
    )

    assert df[NAME].iloc[12] == pytest.approx(1_800 + 540 + 600)
    assert df[NAME].iloc[24] == pytest.approx(2_940 + 2_340)


@pytest.mark.parametrize(
    ("age", "months", "value", "bonus"),
    [(24, 11, 0.0, 200), (25, 0, 0.0, 0), (20, 0, 100.0, 0)],
)
@pytest.mark.spec("AVD-01", "AVD-03")
def test_young_saver_bonus_is_paid_once(
    age: int, months: int, value: float, bonus: float
) -> None:
    df = forecast_wealth(
        _profile(age, current_age_months=months),
        [_depot(monthly_contribution=150, current_value=value), _cash()],
    )

    assert df[NAME].iloc[12] == pytest.approx(value + 2_340 + bonus)
    assert df[NAME].iloc[24] == pytest.approx(value + 2 * 2_340 + bonus)


def test_partial_last_year_earns_its_allowance_then_contributions_stop() -> (
    None
):
    # 66 years and 6 months old: five payments before retirement at 67.
    df = forecast_wealth(
        _profile(66, current_age_months=6),
        [_depot(monthly_contribution=150, avd_payout_start_age=70), _cash()],
    )

    paid = 5 * 150
    allowance = 180 + 0.25 * (paid - 360)
    assert _at(df, 66, 11)[NAME] == pytest.approx(paid)
    assert _at(df, 67)[NAME] == pytest.approx(paid + allowance)
    assert _at(df, 69, 11)[NAME] == pytest.approx(paid + allowance)


def test_payout_before_retirement_stops_contributions() -> None:
    df = forecast_wealth(
        _profile(64, retirement_age=68),
        [
            _depot(monthly_contribution=150, avd_payout_start_age=65),
            _cash(),
        ],
    )

    # Eleven payments, then the year is settled and the payout begins. All
    # of it lands in Cash, because there is no withdrawal need yet.
    capital = 1_650 + 180 + 0.25 * (1_650 - 360)
    first = capital / 240
    assert _at(df, 65)[NAME] == pytest.approx(capital - first)
    assert _at(df, 65)["Cash"] == pytest.approx(first)
    assert _at(df, 67, 11)["Cash"] == pytest.approx(36 * first)


@pytest.mark.spec("AVD-01")
def test_growing_contribution_is_capped_at_the_contract_maximum() -> None:
    df = forecast_wealth(
        _profile(40),
        [
            _depot(
                monthly_contribution=570,
                monthly_contribution_growth_rate=0.1,
            ),
            _cash(),
        ],
    )

    for year in (1, 2, 3):
        assert df[NAME].iloc[12 * year] == pytest.approx(year * (6_840 + 540))


@pytest.mark.spec("AVD-01", "AVD-03")
def test_tax_refund_goes_to_the_person_not_the_depot() -> None:
    df = forecast_wealth(
        _profile(40),
        [
            _depot(
                monthly_contribution=150,
                avd_marginal_tax_rate=0.42 * 1.055,
            ),
            _cash(),
        ],
    )

    assert df[NAME].iloc[12] == pytest.approx(2_340)
    assert df["Cash"].iloc[12] == pytest.approx(496.854)
    # The yearly support has its own column; the cashflow stays monthly.
    assert df["net_cashflow"].iloc[12] == pytest.approx(150)
    assert df["depot_subsidy"].iloc[12] == pytest.approx(540 + 496.854)
    assert df["depot_subsidy"].iloc[1:12].sum() == 0


def test_subsidy_column_exists_only_with_an_active_depot() -> None:
    inactive = _depot(current_value=1_000, active=False)

    for assets in ([_cash()], [_cash(), inactive]):
        assert "depot_subsidy" not in forecast_wealth(_profile(40), assets)


@pytest.mark.spec("AVD-01", "AVD-04")
def test_monthly_option_pays_equal_instalments_and_ends_at_zero() -> None:
    df = forecast_wealth(
        _profile(60),
        [_depot(current_value=21_600), _cash()],
    )

    assert _at(df, 66, 11)[NAME] == pytest.approx(21_600)
    assert _at(df, 67)[NAME] == pytest.approx(21_500)
    assert _at(df, 84, 10)[NAME] == pytest.approx(100)
    assert _at(df, 84, 11)[NAME] == 0.0
    assert _at(df, 90)["Cash"] == pytest.approx(21_600)


@pytest.mark.spec("AVD-01")
def test_lump_sum_option_pays_once_and_then_less_per_month() -> None:
    df = forecast_wealth(
        _profile(60),
        [
            _depot(
                current_value=21_600,
                avd_payout_option=DepotPayoutOption.LUMP_SUM,
                avd_lump_sum_ratio=0.3,
                avd_lump_sum_tax_rate=0.25,
                avd_payout_tax_rate=0.1,
            ),
            _cash(),
        ],
    )

    lump = 0.3 * 21_600
    instalment = 0.7 * 100
    row = _at(df, 67)
    assert row[NAME] == pytest.approx(21_600 - lump - instalment)
    assert row["Cash"] == pytest.approx(0.75 * lump + 0.9 * instalment)
    assert row["taxes"] == pytest.approx(0.25 * lump + 0.1 * instalment)
    assert _at(df, 67, 1)["Cash"] == pytest.approx(
        row["Cash"] + 0.9 * instalment
    )
    assert _at(df, 84, 11)[NAME] == 0.0


@pytest.mark.parametrize("rate", [-0.05, 0.0, 0.06])
@pytest.mark.parametrize("option", list(DepotPayoutOption))
@pytest.mark.parametrize("end_age", [85, 90])
@pytest.mark.spec("AVD-04")
def test_plan_ends_at_exactly_zero(
    rate: float, option: DepotPayoutOption, end_age: int
) -> None:
    df = forecast_wealth(
        _profile(50, end_age=95),
        [
            _depot(
                current_value=100_000,
                monthly_contribution=300,
                annual_gain_rate=rate,
                avd_payout_option=option,
                avd_payout_end_age=end_age,
            ),
            _cash(),
        ],
    )

    assert _at(df, end_age - 1, 10)[NAME] > 0
    assert _at(df, end_age - 1, 11)[NAME] == 0.0
    assert _at(df, 95)[NAME] == 0.0
    assert (df[NAME] >= 0).all()


def test_instalment_is_reviewed_yearly() -> None:
    df = forecast_wealth(
        _profile(66),
        [_depot(current_value=100_000, annual_gain_rate=0.06), _cash()],
    )

    paid = df["Cash"].diff()
    start = df.index[(df["age_years"] == 67) & (df["age_months"] == 0)][0]
    first_year = paid.iloc[start : start + 12]
    assert first_year.max() == pytest.approx(first_year.min())
    balance = df[NAME].iloc[start + 11]
    assert paid.iloc[start + 12] == pytest.approx(balance / (17 * 12))
    assert paid.iloc[start + 12] > first_year.iloc[0]


@pytest.mark.spec("AVD-01", "AVD-04")
def test_locked_balance_is_never_drawn_for_a_shortfall() -> None:
    # Nothing else is left: withdrawals, a purchase and a Notgroschen top-up
    # must all leave the depot alone and become debt (or be skipped).
    locked = _depot(current_value=50_000, avd_payout_start_age=70)
    assets = [
        locked,
        _cash(1_000),
        _cash(
            5_000,
            name="Buffer",
            notgroschen=True,
            notgroschen_keep_inflation=True,
            notgroschen_inflation_rate=0.05,
        ),
        Asset(
            name="Car",
            asset_type=AssetType.INVESTMENT,
            current_value=0,
            investment_kind=InvestmentKind.ONE_TIME,
            investment_amount=20_000,
            investment_age=66,
        ),
    ]
    df = forecast_wealth(
        _profile(65), assets, WithdrawalPlan(monthly_withdrawal=1_000)
    )

    before = df[df["age_years"] < 70]
    assert (before[NAME] == 50_000).all()
    # From 70 on, only the plan's own instalments leave the depot.
    assert _at(df, 70)[NAME] == pytest.approx(50_000 - 50_000 / 180)
    assert _at(df, 69, 11)["total"] < _at(df, 69, 11)[NAME]


@pytest.mark.spec("AVD-01")
def test_payout_offsets_the_need_and_surplus_is_credited() -> None:
    plan = WithdrawalPlan(
        monthly_withdrawal=150,
        state_pension=StatePension(
            current_monthly_amount=100,
            start_age=67,
            tax_rate=0.0,
            adjustment_rate=0.0,
        ),
    )
    df = forecast_wealth(
        _profile(66), [_depot(current_value=21_600), _cash(1_000)], plan
    )

    # Need 150, pension 100, depot 100: 50 is spent and 50 is left over.
    row = _at(df, 67)
    assert row["Cash"] == pytest.approx(1_050)
    assert row["net_cashflow"] == pytest.approx(-50)
    # After the plan has ended, the need comes out of Cash again.
    assert _at(df, 85)["Cash"] == pytest.approx(_at(df, 84, 11)["Cash"] - 50)


@pytest.mark.spec("AVD-01")
def test_payout_below_the_need_reduces_the_withdrawal() -> None:
    df = forecast_wealth(
        _profile(66),
        [_depot(current_value=21_600), _cash(100_000)],
        WithdrawalPlan(monthly_withdrawal=300),
    )

    row = _at(df, 67)
    assert row["Cash"] == pytest.approx(100_000 - 200)
    assert row["net_cashflow"] == pytest.approx(-300)


def test_surplus_repays_debt_first() -> None:
    df = forecast_wealth(
        _profile(65),
        [
            _depot(current_value=21_600),
            _cash(),
            Asset(
                name="Car",
                asset_type=AssetType.INVESTMENT,
                current_value=0,
                investment_amount=250,
                investment_age=66,
            ),
        ],
    )

    assert _at(df, 67, 1)["Cash"] == 0.0
    assert _at(df, 67, 2)["Cash"] == pytest.approx(50)


@pytest.mark.parametrize("option", list(DepotPayoutOption))
@pytest.mark.parametrize("retirement_age", [63, 67, 70])
@pytest.mark.parametrize("need", [0, 700, 4_000])
@pytest.mark.spec("AVD-05")
def test_money_is_conserved(
    option: DepotPayoutOption, retirement_age: int, need: float
) -> None:
    """Without growth, every change in wealth is a cashflow, a subsidy or a tax."""
    df = forecast_wealth(
        _profile(23, retirement_age=retirement_age),
        [
            _depot(
                monthly_contribution=250,
                monthly_contribution_growth_rate=0.03,
                avd_children=2,
                avd_child_benefit_end_age=50,
                avd_marginal_tax_rate=0.4,
                avd_payout_option=option,
                avd_payout_tax_rate=0.2,
                avd_lump_sum_tax_rate=0.35,
            ),
            _cash(50_000, monthly_contribution=100),
        ],
        WithdrawalPlan(monthly_withdrawal=need),
    )

    change = df["total"].diff().iloc[1:]
    expected = (df["net_cashflow"] + df["depot_subsidy"] - df["taxes"]).iloc[
        1:
    ]
    # The insolvency floor forgives debt, so compare only above it.
    solvent = df["total"].iloc[1:] > -99_999
    assert solvent.any()
    pd.testing.assert_series_equal(
        change[solvent], expected[solvent], check_names=False, atol=1e-6
    )


def test_unsubsidised_contributions_are_taxed_lower() -> None:
    def total_tax(contribution: float, years: int) -> float:
        df = forecast_wealth(
            _profile(67 - years),
            [
                _depot(
                    monthly_contribution=contribution,
                    avd_payout_tax_rate=0.2,
                ),
                _cash(),
            ],
        )
        return float(df["taxes"].sum())

    # Nineteen full years and one of eleven payments. Without growth there is
    # no gain, so whatever exceeds 1,800 EUR a year comes back tax-free.
    last_year = 1_650 + 180 + 0.25 * 1_290
    assert total_tax(150, 20) == pytest.approx(0.2 * (19 * 2_340 + last_year))
    assert total_tax(450, 20) == pytest.approx(0.2 * 20 * 2_340)


def test_running_payout_continues_without_a_second_lump_sum() -> None:
    df = forecast_wealth(
        _profile(75),
        [
            _depot(
                current_value=12_000,
                avd_payout_option=DepotPayoutOption.LUMP_SUM,
            ),
            _cash(),
        ],
    )

    # 119 payments are left between month 1 and the plan end at 85.
    assert df["Cash"].iloc[1] == pytest.approx(12_000 / 119)
    assert _at(df, 84, 11)[NAME] == 0.0


def test_payout_due_at_the_forecast_start_includes_the_lump_sum() -> None:
    df = forecast_wealth(
        _profile(67),
        [
            _depot(
                current_value=10_000,
                avd_payout_option=DepotPayoutOption.LUMP_SUM,
            ),
            _cash(),
        ],
    )

    assert df["Cash"].iloc[1] == pytest.approx(3_000 + 7_000 / 215)


def test_default_tax_rates_come_from_the_config() -> None:
    rules = get_config().avd
    df = forecast_wealth(
        _profile(60),
        [
            _depot(
                current_value=21_600,
                avd_payout_option=DepotPayoutOption.LUMP_SUM,
                avd_payout_tax_rate=None,
                avd_lump_sum_tax_rate=None,
            ),
            _cash(),
        ],
    )

    assert _at(df, 67)["taxes"] == pytest.approx(
        6_480 * rules.teilkapitalauszahlung_steuersatz
        + 70 * rules.auszahlung_steuersatz
    )


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"monthly_contribution": 571}, "at most 6,840"),
        ({"avd_children": -1}, "children"),
        ({"avd_payout_start_age": 64}, "between age 65 and 70"),
        ({"avd_payout_start_age": 71}, "between age 65 and 70"),
        ({"avd_payout_end_age": 84}, "before age 85"),
        (
            {
                "avd_payout_option": DepotPayoutOption.LUMP_SUM,
                "avd_lump_sum_ratio": 0.31,
            },
            "30%",
        ),
        ({"avd_payout_option": "weekly"}, "payout option"),
        ({"avd_marginal_tax_rate": 1.0}, "marginal tax rate"),
        ({"avd_payout_tax_rate": -0.1}, "payout tax rate"),
    ],
)
@pytest.mark.spec("AVD-01", "FCST-04")
def test_inputs_outside_the_law_are_rejected(
    overrides: dict[str, Any], message: str
) -> None:
    depot = _depot(**overrides)
    with pytest.raises(ValueError, match=message):
        forecast_wealth(_profile(40), [depot, _cash()])
    # A hidden what-if row must not block the forecast.
    forecast_wealth(_profile(40), [replace(depot, active=False), _cash()])


@pytest.mark.spec("FCST-04")
def test_depot_needs_an_asset_to_pay_into() -> None:
    buffer_ = _cash(5_000, name="Buffer", notgroschen=True)
    for others in ([], [buffer_]):
        with pytest.raises(ValueError, match="requires at least one active"):
            forecast_wealth(_profile(40), [_depot(), *others])


@pytest.mark.spec("FCST-04")
def test_second_depot_and_finished_plan_are_rejected() -> None:
    with pytest.raises(ValueError, match="Only one active"):
        forecast_wealth(
            _profile(40),
            [_depot(), _depot(name="Second"), _cash()],
        )
    with pytest.raises(ValueError, match="after the current age"):
        forecast_wealth(_profile(86), [_depot(current_value=1), _cash()])


@pytest.mark.spec("FCST-04")
def test_plan_without_a_single_payout_month_is_rejected() -> None:
    assets = [
        _depot(current_value=100_000, annual_gain_rate=0.06),
        _cash(),
    ]
    # One month before the plan end nothing could ever be paid out.
    with pytest.raises(ValueError, match="at least two months after"):
        forecast_wealth(
            _profile(84, current_age_months=11, end_age=95), assets
        )

    df = forecast_wealth(
        _profile(84, current_age_months=10, end_age=95), assets
    )
    assert df[NAME].iloc[1] == 0.0
    assert df["Cash"].iloc[1] == pytest.approx(100_000)


@pytest.mark.parametrize(
    ("monthly", "growth", "first_year", "second_year"),
    [
        # Exactly 120 EUR in year 1 earns the allowance, 118.80 EUR does not.
        (10, -0.01, 120 + 60, 118.8),
        # Exactly the maximum in year 1, capped from year 2 on.
        (570, 0.05, 6_840 + 540, 6_840 + 540),
        (100, 0.1, 1_200 + 390, 1_320 + 420),
    ],
)
@pytest.mark.spec("CONT-04")
def test_all_twelve_payments_of_a_year_are_equal(
    monthly: float, growth: float, first_year: float, second_year: float
) -> None:
    df = forecast_wealth(
        _profile(40),
        [
            _depot(
                monthly_contribution=monthly,
                monthly_contribution_growth_rate=growth,
            ),
            _cash(),
        ],
    )

    balance = df[NAME]
    assert balance.iloc[12] == pytest.approx(first_year)
    assert balance.iloc[11] == pytest.approx(11 * monthly)
    assert balance.iloc[24] - balance.iloc[12] == pytest.approx(second_year)


def test_last_year_before_a_birthday_stop_has_eleven_payments() -> None:
    def last_allowance(monthly: float) -> float:
        df = forecast_wealth(
            _profile(65),
            [
                _depot(monthly_contribution=monthly, avd_payout_start_age=70),
                _cash(),
            ],
        )
        return _at(df, 67)[NAME] - _at(df, 66, 11)[NAME]

    assert last_allowance(150) == pytest.approx(502.5)
    assert last_allowance(10) == 0


def test_child_allowance_without_an_end_age_is_never_dropped() -> None:
    df = forecast_wealth(
        _profile(64),
        [_depot(monthly_contribution=150, avd_children=1), _cash()],
    )

    assert df[NAME].iloc[24] == pytest.approx(2 * (2_340 + 300))
