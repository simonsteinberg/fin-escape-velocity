"""Forecast tests for depot contributions after an early retirement."""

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
    BAVStrategy,
    DepotPayoutOption,
    InvestmentKind,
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
        "monthly_contribution": 150.0,
        "avd_payout_tax_rate": 0.0,
        "avd_lump_sum_tax_rate": 0.0,
        "avd_contribute_after_retirement": True,
    }
    return Asset(**(fields | overrides))


def _asset(kind: AssetType, value: float, **overrides: Any) -> Asset:
    fields: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(fields | overrides))


def _cash(value: float, **overrides: Any) -> Asset:
    return _asset(AssetType.CASH, value, **overrides)


def _etf(value: float, **overrides: Any) -> Asset:
    return _asset(AssetType.ETF, value, **overrides)


def _buffer(value: float, rate: float = 0.0) -> Asset:
    return _cash(
        value,
        name="Buffer",
        notgroschen=True,
        notgroschen_keep_inflation=rate > 0,
        notgroschen_inflation_rate=rate,
    )


def _profile(age: int = 60, **overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": age,
        "retirement_age": 60,
        "end_age": 90,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _at(df: pd.DataFrame, age: int, month: int = 0) -> pd.Series:
    row = df[(df["age_years"] == age) & (df["age_months"] == month)]
    return row.iloc[0]


@pytest.mark.spec("AVD-07")
def test_switch_off_gives_the_result_from_before_the_feature() -> None:
    # The figures were computed with the engine before the switch existed.
    df = forecast_wealth(
        _profile(
            56,
            current_age_months=5,
            average_inflation_rate=0.02,
            debt_interest_rate=0.08,
        ),
        [
            Asset(
                name=NAME,
                asset_type=AssetType.ALTERSVORSORGEDEPOT,
                current_value=20_000,
                monthly_contribution=200,
                monthly_contribution_growth_rate=0.02,
                avd_marginal_tax_rate=0.42,
                avd_payout_option=DepotPayoutOption.LUMP_SUM,
            ),
            Asset(
                name="ETF",
                asset_type=AssetType.ETF,
                current_value=400_000,
                initial_cost_basis=200_000,
                monthly_contribution=500,
            ),
            Asset(
                name="Cash", asset_type=AssetType.CASH, current_value=50_000
            ),
        ],
        WithdrawalPlan(monthly_withdrawal=1_500),
    )

    columns = [NAME, "ETF", "Cash", "total", "taxes"]
    expected = {
        60: [36460.41993748, 516635.03266439, 50756.93812965, 603852.3907, 0],
        67: [38198.42637206, 605501.59330596, 40179.55259357, 683879.5723],
        90: [0, 1006406.2153025, 19608.64733497, 1026014.8626, 267.4448238],
    }
    expected[67].append(4762.4028062)
    for age, values in expected.items():
        assert list(_at(df, age)[columns]) == pytest.approx(values, abs=1e-3)
    assert df["taxes"].sum() == pytest.approx(128553.0754441)
    assert df["net_cashflow"].sum() == pytest.approx(-764383.2101488)


@pytest.mark.parametrize("retirement_age", [65, 67])
@pytest.mark.spec("AVD-07")
def test_switch_changes_nothing_without_an_early_retirement(
    retirement_age: int,
) -> None:
    def run(on: bool) -> pd.DataFrame:
        depot = _depot(
            avd_payout_start_age=65, avd_contribute_after_retirement=on
        )
        return forecast_wealth(
            _profile(55, retirement_age=retirement_age),
            [depot, _etf(100_000, initial_cost_basis=1)],
            WithdrawalPlan(monthly_withdrawal=500),
        )

    pd.testing.assert_frame_equal(run(True), run(False), check_exact=True)


@pytest.mark.spec("AVD-02", "AVD-08")
def test_contributions_run_from_cash_until_the_payout_starts() -> None:
    df = forecast_wealth(_profile(), [_depot(), _cash(50_000)])

    # 84 months to age 67; the month of the payout start has no payment.
    paid = 83 * 150
    last_year = 180 + 0.25 * (11 * 150 - 360)
    before = _at(df, 66, 11)
    assert before["Cash"] == pytest.approx(50_000 - paid)
    assert before[NAME] == pytest.approx(paid + 6 * 540)
    capital = paid + 6 * 540 + last_year
    assert _at(df, 67)[NAME] == pytest.approx(capital * (1 - 1 / 216))
    # An internal transfer is neither income nor spending.
    assert df["net_cashflow"].abs().max() == pytest.approx(0)


@pytest.mark.parametrize("payout_start", [65, 70])
@pytest.mark.spec("AVD-08")
def test_contributions_follow_the_chosen_payout_start(
    payout_start: int,
) -> None:
    df = forecast_wealth(
        _profile(),
        [_depot(avd_payout_start_age=payout_start), _cash(50_000)],
    )

    months = (payout_start - 60) * 12 - 1
    assert _at(df, payout_start - 1, 11)["Cash"] == pytest.approx(
        50_000 - months * 150
    )


@pytest.mark.spec("AVD-08")
def test_retirement_inside_a_contribution_year_keeps_the_year_whole() -> None:
    # Retirement comes in month 7, so the year has six payments from income
    # and six from Cash. Allowance, refund and adaption see one year.
    df = forecast_wealth(
        _profile(59, current_age_months=5),
        [
            _depot(
                monthly_contribution_growth_rate=0.1,
                avd_children=1,
                avd_marginal_tax_rate=0.4,
            ),
            _cash(50_000),
        ],
    )

    assert df["Cash"].iloc[6] == pytest.approx(50_000)
    assert df["Cash"].iloc[7] == pytest.approx(50_000 - 150)
    assert df["depot_subsidy"].iloc[:12].sum() == 0
    allowance = 540 + 300
    refund = 0.4 * (1_800 + allowance) - allowance
    assert df["depot_subsidy"].iloc[12] == pytest.approx(allowance + refund)
    assert df[NAME].iloc[12] == pytest.approx(1_800 + allowance)
    assert df["Cash"].iloc[12] == pytest.approx(50_000 - 6 * 150 + refund)
    assert df[NAME].iloc[13] - df[NAME].iloc[12] == pytest.approx(165)


@pytest.mark.spec("AVD-01")
def test_yearly_maximum_holds_across_the_retirement() -> None:
    df = forecast_wealth(
        _profile(59, current_age_months=5),
        [
            _depot(
                monthly_contribution=570, monthly_contribution_growth_rate=0.1
            ),
            _cash(100_000),
        ],
    )

    for year in (1, 2, 3):
        assert df[NAME].iloc[12 * year] == pytest.approx(year * (6_840 + 540))
    assert df["Cash"].iloc[12] - df["Cash"].iloc[24] == pytest.approx(6_840)


@pytest.mark.spec("AVD-02", "AVD-08")
def test_etf_sale_for_a_contribution_is_taxed_like_any_other() -> None:
    config = get_config()
    df = forecast_wealth(
        _profile(),
        [
            _depot(monthly_contribution=500),
            _etf(100_000, initial_cost_basis=0),
        ],
    )

    # Pure gain: 70% is taxable and the allowance covers two sales of 500.
    share, rate = config.etf.taxable_share, config.capital_gains_tax_rate
    allowance = config.etf.steuerfreibetrag_euro
    free_months = int(allowance / (500 * share))
    assert df["taxes"].iloc[1 : free_months + 1].sum() == 0
    month = free_months + 2
    row, previous = df.iloc[month], df.iloc[month - 1]
    gross = 500 / (1 - share * rate)
    assert row["taxes"] == pytest.approx(gross - 500)
    assert previous["ETF"] - row["ETF"] == pytest.approx(gross)
    assert row[NAME] - previous[NAME] == pytest.approx(500)
    assert row["net_cashflow"] == pytest.approx(0)


@pytest.mark.spec("AVD-02", "AVD-08")
def test_only_etf_and_regular_cash_are_sold() -> None:
    bav = _asset(
        AssetType.BAV,
        80_000,
        bav_strategy=BAVStrategy.INCOME,
        bav_retirement_age=60,
    )
    df = forecast_wealth(
        _profile(),
        [_depot(), bav, _buffer(10_000), _etf(3_000), _cash(1_000)],
    )

    assert (df["bAV"] == 80_000).all()
    assert (df["Buffer"] == 10_000).all()
    assert df["ETF"].iloc[1] == pytest.approx(3_000 - 112.5)
    assert df["Cash"].iloc[1] == pytest.approx(1_000 - 37.5)
    # When both are used up, the contributions simply end.
    assert df[NAME].iloc[:84].max() == pytest.approx(
        4_000 + 2 * 540 + 180 + 10
    )
    assert (df["total"] >= 0).all()


@pytest.mark.spec("AVD-02", "AVD-08")
def test_living_costs_come_first_and_the_rest_is_paid_in() -> None:
    df = forecast_wealth(
        _profile(),
        [_depot(), _cash(2_000)],
        WithdrawalPlan(monthly_withdrawal=900),
    )

    # Month 1: 900 + 150. Month 2: 900, then only 50 are left to pay in.
    assert df["Cash"].iloc[1] == pytest.approx(950)
    assert df["Cash"].iloc[2] == 0
    assert df[NAME].iloc[2] == pytest.approx(200)
    assert df["net_cashflow"].iloc[2] == pytest.approx(-900)
    # From month 3 the need is borrowed and nothing is paid in.
    assert df[NAME].iloc[3] == pytest.approx(200)
    assert df["total"].iloc[3] == pytest.approx(200 - 900)


@pytest.mark.spec("AVD-08")
def test_partial_contribution_is_what_the_sale_brings_after_tax() -> None:
    config = get_config()
    df = forecast_wealth(
        _profile(),
        [_depot(monthly_contribution=570), _etf(1_900, initial_cost_basis=0)],
    )

    share, rate = config.etf.taxable_share, config.capital_gains_tax_rate
    taxable = 1_900 * share - config.etf.steuerfreibetrag_euro
    net = 1_900 - taxable * rate
    assert df["ETF"].iloc[4] == 0
    assert df[NAME].iloc[4] == pytest.approx(net)
    assert df["taxes"].iloc[1:5].sum() == pytest.approx(taxable * rate)


@pytest.mark.spec("AVD-02")
def test_purchase_and_loan_payment_go_before_the_contribution() -> None:
    def purchase(kind: InvestmentKind, **fields: Any) -> Asset:
        return _asset(
            AssetType.INVESTMENT,
            0,
            investment_kind=kind,
            investment_age=61,
            **fields,
        )

    car = purchase(InvestmentKind.ONE_TIME, investment_amount=3_000)
    df = forecast_wealth(_profile(), [_depot(), _cash(11 * 150 + 3_040), car])
    # 3,040 are left in month 12: the car, then 40 of the contribution.
    assert df["Cash"].iloc[12] == 0
    paid = 11 * 150 + 40
    assert df[NAME].iloc[12] == pytest.approx(paid + 180 + 0.25 * (paid - 360))
    assert df["total"].iloc[12] == pytest.approx(df[NAME].iloc[12])

    loan = purchase(
        InvestmentKind.LONG_TERM,
        investment_amount=3_000,
        investment_monthly_payment=1_000,
    )
    df = forecast_wealth(_profile(), [_depot(), _cash(12 * 150 + 1_040), loan])
    assert df["Cash"].iloc[13] == 0
    assert df[NAME].iloc[13] - df[NAME].iloc[12] == pytest.approx(40)


@pytest.mark.spec("AVD-02", "AVD-08")
def test_nothing_is_paid_in_while_there_is_debt() -> None:
    inheritance = Asset(
        name="Gift",
        asset_type=AssetType.INHERITANCE,
        current_value=0,
        inheritance_gross_amount=20_000,
        inheritance_age=62,
    )
    df = forecast_wealth(
        _profile(),
        [_depot(), _cash(0), inheritance],
        WithdrawalPlan(monthly_withdrawal=100),
    )

    assert _at(df, 61, 11)[NAME] == 0
    assert _at(df, 61, 11)["total"] == pytest.approx(-2_300)
    # The inheritance clears the debt and the contributions start again. This
    # month also closes a contribution year, with 75 EUR of allowance.
    assert _at(df, 62)[NAME] == pytest.approx(150 + 75)


@pytest.mark.parametrize(
    ("price", "pays_in"), [(35_000, True), (41_000, False)]
)
@pytest.mark.spec("AVD-08")
def test_old_debt_blocks_contributions_even_next_to_a_large_etf(
    price: float, pays_in: bool
) -> None:
    def run(on: bool) -> pd.DataFrame:
        return forecast_wealth(
            _profile(40, debt_interest_rate=0.08),
            [
                _depot(avd_contribute_after_retirement=on),
                _etf(
                    20_000, annual_gain_rate=0.06, monthly_contribution=1_500
                ),
                _asset(
                    AssetType.INVESTMENT,
                    0,
                    investment_amount=price,
                    investment_age=41,
                ),
            ],
            WithdrawalPlan(monthly_withdrawal=1_000),
        )

    # Savings never repay debt, so the dearer purchase leaves an overdraft.
    df = run(True)
    assert _at(df, 60)["ETF"] > 600_000
    assert df.equals(run(False)) is not pays_in


@pytest.mark.spec("AVD-02")
def test_buffer_top_up_goes_before_the_contribution() -> None:
    df = forecast_wealth(
        _profile(), [_depot(), _buffer(100_000, rate=0.02), _cash(200)]
    )

    top_up = 100_000 * (1.02 ** (1 / 12) - 1)
    assert df["Buffer"].iloc[1] == pytest.approx(100_000 + top_up)
    assert df[NAME].iloc[1] == pytest.approx(200 - top_up)
    assert df["total"].iloc[1] == pytest.approx(100_200)


@pytest.mark.spec("DEBT-03")
def test_contributions_never_bring_the_total_below_the_floor() -> None:
    floor = get_config().insolvency.schwelle_euro
    df = forecast_wealth(
        _profile(debt_interest_rate=0.08),
        [_depot(), _cash(20_000)],
        WithdrawalPlan(monthly_withdrawal=3_000),
    )

    assert df["total"].min() == pytest.approx(-floor)


@pytest.mark.parametrize("need", [0, 700, 2_500])
@pytest.mark.parametrize("months", [0, 5])
@pytest.mark.parametrize("option", list(DepotPayoutOption))
@pytest.mark.spec("AVD-05")
def test_money_is_conserved(
    need: float, months: int, option: DepotPayoutOption
) -> None:
    df = forecast_wealth(
        _profile(50, current_age_months=months, retirement_age=58),
        [
            _depot(
                monthly_contribution=300,
                monthly_contribution_growth_rate=0.03,
                avd_children=2,
                avd_marginal_tax_rate=0.4,
                avd_payout_option=option,
                avd_payout_tax_rate=0.2,
                avd_lump_sum_tax_rate=0.35,
            ),
            _etf(90_000, initial_cost_basis=20_000),
            _cash(30_000, monthly_contribution=100),
            _buffer(10_000, rate=0.02),
        ],
        WithdrawalPlan(monthly_withdrawal=need),
    )

    expected = df["net_cashflow"] + df["depot_subsidy"] - df["taxes"]
    solvent = (df["total"] > -99_999) & (df.index > 0)
    assert solvent.sum() > 12 * 15
    pd.testing.assert_series_equal(
        df["total"].diff()[solvent],
        expected[solvent],
        check_names=False,
        atol=1e-6,
    )
    # In retirement only the living costs count as cashflow.
    retired = solvent & (df["age_years"] >= 58)
    assert (df["net_cashflow"][retired] + need).abs().max() < 1e-6


@pytest.mark.parametrize("retirement_age", [60, 70])
@pytest.mark.parametrize(
    ("etf_values", "shares"),
    [
        ([50_000], [1.0]),
        ([30_000, 10_000], [0.75, 0.25]),
        ([0], [1.0]),
        ([0, 0], [0.5, 0.5]),
    ],
)
@pytest.mark.spec("AVD-09")
def test_one_time_payment_is_invested_in_the_etf_in_the_same_month(
    retirement_age: int, etf_values: list[float], shares: list[float]
) -> None:
    etfs = [
        _etf(value, name=f"ETF {i}", annual_gain_rate=0.06)
        for i, value in enumerate(etf_values)
    ]
    depot = _depot(
        current_value=100_000,
        monthly_contribution=0,
        avd_payout_option=DepotPayoutOption.LUMP_SUM,
        avd_lump_sum_tax_rate=0.3,
    )
    profile = _profile(66, retirement_age=retirement_age)

    def run(option: DepotPayoutOption) -> pd.DataFrame:
        return forecast_wealth(
            profile,
            [replace(depot, avd_payout_option=option), *etfs, _cash(9_000)],
        )

    df = run(DepotPayoutOption.LUMP_SUM)
    previous, row = _at(df, 66, 11), _at(df, 67)
    growth = 1.06 ** (1 / 12)
    net = 0.7 * 30_000
    instalment = 70_000 / 216
    for etf, share in zip(etfs, shares, strict=True):
        assert row[etf.name] == pytest.approx(
            (previous[etf.name] + share * (net + instalment)) * growth
        )
    assert row["Cash"] == previous["Cash"]


@pytest.mark.spec("AVD-09")
def test_one_time_payment_in_retirement_repays_debt_first() -> None:
    df = forecast_wealth(
        _profile(66),
        [
            _depot(
                current_value=100_000,
                monthly_contribution=0,
                avd_payout_option=DepotPayoutOption.LUMP_SUM,
            ),
            _etf(0, annual_gain_rate=0.06),
        ],
        WithdrawalPlan(monthly_withdrawal=1_000),
    )

    # Eleven months of living costs were borrowed. The instalment covers part
    # of this month's need and the rest is sold again from the new balance.
    need = 1_000 - 70_000 / 216
    assert _at(df, 67)["ETF"] == pytest.approx(
        (30_000 - 11_000 - need) * 1.06 ** (1 / 12)
    )
