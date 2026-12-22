"""Income tax and insurance of a forecast, checked against own arithmetic.

The expected values use the tariff and the rates of 2026 as written in the
sources, not the calculators of the application.
"""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest
from conftest import config_without_charges
from test_uncertainty import _random_case

from finev.config import get_config
from finev.forecast import explain_forecast, forecast_wealth
from finev.income_tax import total_tax
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    FilingStatus,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.uncertainty import without_scenario

#: Minimum contribution of a voluntary member: 16.9% health and 3.6% care on
#: 1,318.33 EUR. This is also the figure in docs/sources/income-tax.md.
_MINIMUM = 1_318.33 * (0.169 + 0.036)
#: Limits of 2026 for a job between 603 and 2,000 EUR a month.
_LOW, _HIGH = 603.0, 2_000.0


def _tariff(income: float) -> float:
    """Return the tax of § 32a EStG for 2026, without surcharge."""
    if income <= 12_348:
        return 0.0
    if income <= 17_799:
        y = (income - 12_348) / 10_000
        return (914.51 * y + 1_400) * y
    if income <= 69_878:
        z = (income - 17_799) / 10_000
        return (173.10 * z + 2_397) * z + 1_034.87
    assert income <= 277_825
    return 0.42 * income - 11_135.63


def _joint(income: float) -> float:
    return 2 * _tariff(income / 2)


def _profile(**overrides: Any) -> UserProfile:
    """Return a person who retires in the first month, on the birthday."""
    age = overrides.pop("age", 67)
    fields: dict[str, Any] = {
        "current_age_years": age - 1,
        "current_age_months": 11,
        "retirement_age": age,
        "end_age": 70,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
        "start_year": 2026,
    }
    return UserProfile(**(fields | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _cash(value: float = 0.0, **fields: Any) -> Asset:
    return _asset(AssetType.CASH, value, **fields)


def _vbl(monthly: float, age: int = 67) -> Asset:
    return _asset(
        AssetType.VBL_KLASSIK, vbl_monthly_pension=monthly, vbl_start_age=age
    )


def _bav(value: float, strategy: BAVStrategy, age: int, end: int) -> Asset:
    return _asset(
        AssetType.BAV,
        value,
        bav_strategy=strategy,
        bav_retirement_age=age,
        bav_payout_end_age=end,
    )


def _job(gross: float, start: int, end: int) -> Asset:
    return _asset(
        AssetType.PART_TIME_INCOME,
        job_gross_monthly_income=gross,
        job_start_age=start,
        job_end_age=end,
    )


def _plan(
    withdrawal: float = 0.0, pension: float = 0.0, **fields: Any
) -> WithdrawalPlan:
    defaults: dict[str, Any] = {"start_age": 67, "adjustment_rate": 0.0}
    return WithdrawalPlan(
        monthly_withdrawal=withdrawal,
        state_pension=StatePension(pension, **(defaults | fields)),
    )


def _months(
    profile: UserProfile, assets: list[Asset], plan: WithdrawalPlan
) -> pd.DataFrame:
    """Return the monthly cashflow, indexed by the month."""
    return explain_forecast(profile, assets, plan).cashflow


def _year(cashflow: pd.DataFrame, age: int) -> pd.Series:
    """Return the sums of a year of age."""
    year = cashflow[cashflow["age_years"] == age]
    assert len(year) == 12
    return year.sum()


@pytest.mark.spec("INC-18", "INC-22", "PENS-02", "WDR-09")
def test_single_pensioner() -> None:
    """The example of docs/specs/income-tax.md."""
    cashflow = _months(
        _profile(childless=True), [_cash(50_000)], _plan(1_400, 1_500)
    )
    insurance = 18_000 * (0.0875 + 0.042)
    taxable = 18_000 * 0.84 - 102 - 36 - insurance
    assert taxable == pytest.approx(12_651)
    tax = _tariff(taxable)
    year = _year(cashflow, 68)
    assert year["income_tax"] == pytest.approx(tax)
    assert year["social_insurance"] == pytest.approx(insurance)
    # Every month is alike, and Cash pays what the pension leaves open.
    left = 1_500 - (tax + insurance) / 12
    assert left == pytest.approx(1_302.1, abs=0.05)
    month = cashflow.loc[20]
    assert month["from_cash"] == pytest.approx(1_400 - left)
    assert cashflow["total"].diff().loc[20] == pytest.approx(left - 1_400)


@pytest.mark.spec("INC-02", "INC-21")
@pytest.mark.parametrize("partner", [0.0, 20_000.0])
def test_married_pensioner(partner: float) -> None:
    profile = _profile(
        filing_status=FilingStatus.MARRIED, partner_income=partner
    )
    year = _year(_months(profile, [_cash()], _plan(0, 3_000)), 68)
    own = 36_000 * 0.84 - 102 - 36 - 36_000 * (0.0875 + 0.036)
    assert year["income_tax"] == pytest.approx(
        _joint(own + partner) - _joint(partner)
    )

    single = replace(profile, filing_status=FilingStatus.SINGLE)
    alone = _year(_months(single, [_cash()], _plan(0, 3_000)), 68)
    assert alone["income_tax"] == pytest.approx(_tariff(own))


@pytest.mark.spec("INC-21", "INC-25")
def test_partner_income_rises_with_inflation() -> None:
    # The own income falls to nothing next to it, so only the rate counts.
    profile = _profile(
        end_age=80,
        average_inflation_rate=0.03,
        filing_status=FilingStatus.MARRIED,
        partner_income=40_000,
    )
    plan = _plan(0, 1_000, adjustment_rate=0.03)
    cashflow = _months(profile, [_cash()], plan)
    # In today's money the couple is the same every year, only the tax-free
    # part of the pension loses value.
    levels = [1.03**n for n in range(1, 12)]
    for age, level in zip(range(68, 79), levels, strict=True):
        months = cashflow[cashflow["age_years"] == age]
        mean = months["price_level"].mean()
        gross = months["gross_income"].sum() / mean
        free = 0.16 * _year(cashflow, 67)["gross_income"]
        own = gross * (1 - 0.0875 - 0.036) - free / mean - 102 - 36
        tax = _joint(40_000 + own) - _joint(40_000)
        assert months["income_tax"].sum() / mean == pytest.approx(tax, abs=1)
        assert mean == pytest.approx(level, rel=0.02)


@pytest.mark.spec("INC-21")
def test_contributions_can_save_tax_on_the_income_of_the_partner() -> None:
    profile = _profile(
        age=60,
        end_age=62,
        filing_status=FilingStatus.MARRIED,
        partner_income=60_000,
    )
    cashflow = _months(profile, [_cash(100_000)], _plan(1_000))
    paid = 12 * _MINIMUM
    saved = _joint(60_000) - _joint(60_000 - paid - 36)
    year = _year(cashflow, 60)
    assert year["income_tax"] == pytest.approx(-saved)
    assert year["from_cash"] == pytest.approx(12_000 + paid - saved)


@pytest.mark.spec("BAV-07", "INC-18", "INC-24")
@pytest.mark.parametrize("strategy", list(BAVStrategy))
def test_bav_next_to_a_state_pension(strategy: BAVStrategy) -> None:
    """The example of docs/specs/bav.md: 216,000 EUR for 18 years."""
    profile = _profile(childless=True, end_age=95)
    plan = _plan(0, 1_500)
    without = _months(profile, [_cash()], plan)
    cashflow = _months(
        profile, [_cash(), _bav(216_000, strategy, 67, 85)], plan
    )
    # The relief of § 24a EStG for the year after the 64th birthday, 2024.
    taxable, relief = 12_651, 646

    if strategy == BAVStrategy.MONTHLY:
        monthly = 0.175 * (1_000 - 197.75) + 0.042 * 1_000
        taxes = {
            age: _tariff(taxable + 12_000 - relief - 12 * monthly)
            for age in range(67, 85)
        }
        total_insurance = 216 * monthly
    else:
        monthly = 0.175 * (1_800 - 197.75) + 0.042 * 1_800
        first = taxable + 216_000 - relief - 11 * monthly
        # 5.5% surcharge: the tax is far above its exemption limit.
        taxes = {67: _tariff(first) * 1.055}
        taxes |= {
            age: _tariff(taxable - 12 * monthly) for age in range(68, 77)
        }
        taxes[77] = _tariff(taxable - monthly)
        total_insurance = 120 * monthly
    # A payout at once bears the additional tax that it causes.
    paid_taxes = ["income_tax", "one_time_tax"]
    for age, tax in taxes.items():
        assert _year(cashflow, age)[paid_taxes].sum() == pytest.approx(tax), (
            age
        )
    # What the bAV costs over its whole life, next to the state pension.
    extra_tax = sum(tax - _tariff(taxable) for tax in taxes.values())
    extra = cashflow.sum() - without.sum()
    assert extra[paid_taxes].sum() == pytest.approx(extra_tax)
    assert extra["social_insurance"] == pytest.approx(total_insurance)
    assert cashflow["total"].iloc[-1] - without["total"].iloc[
        -1
    ] == pytest.approx(216_000 - extra_tax - total_insurance)


@pytest.mark.spec("INC-24")
def test_a_one_time_payment_counts_for_120_months() -> None:
    cashflow = _months(
        _profile(end_age=80),
        [_cash(), _bav(60_000, BAVStrategy.LUMP_SUM, 68, 85)],
        _plan(0, 1_500),
    )
    base = 1_500 * (0.0875 + 0.036)
    more = 0.175 * (500 - 197.75) + 0.036 * 500
    paid = cashflow["social_insurance"]
    # Paid out in month 13, so it counts in the months 14 to 133.
    assert cashflow.loc[13, "payout_received"] == pytest.approx(60_000)
    assert cashflow.loc[13, "gross_income"] == pytest.approx(1_500)
    assert paid.loc[1:13].tolist() == pytest.approx([base] * 13)
    assert paid.loc[14:133].tolist() == pytest.approx([base + more] * 120)
    assert paid.loc[134:].tolist() == pytest.approx([base] * 24)


@pytest.mark.spec("INC-22", "INC-23", "WDR-09")
def test_early_retirement_until_the_state_pension_starts() -> None:
    """Savings only: the minimum contribution, paid from Cash."""
    cashflow = _months(
        _profile(age=62),
        [_cash(200_000)],
        _plan(1_000, 1_500),
    )
    before = cashflow.loc[1:60]
    assert pytest.approx(270.26, abs=0.005) == _MINIMUM
    assert before["social_insurance"].tolist() == pytest.approx(
        [_MINIMUM] * 60
    )
    assert before["from_cash"].tolist() == pytest.approx(
        [1_000 + _MINIMUM] * 60
    )
    assert (before["income_tax"] == 0).all()
    assert cashflow.loc[61:, "social_insurance"].tolist() == pytest.approx(
        [1_500 * (0.0875 + 0.036)] * 37
    )


@pytest.mark.spec("INC-23", "WDR-09")
def test_a_contribution_that_nothing_can_pay_is_borrowed() -> None:
    cashflow = _months(
        _profile(age=62, end_age=63),
        [_cash()],
        _plan(0),
    )
    assert cashflow.loc[1:, "borrowed"].tolist() == pytest.approx(
        [_MINIMUM] * 13
    )


@pytest.mark.spec("INC-23")
def test_voluntary_member_with_an_occupational_pension() -> None:
    profile = _profile(age=63, end_age=66)

    def paid(pension: float, childless: bool) -> float:
        cashflow = _months(
            replace(profile, childless=childless),
            [_cash(), _vbl(pension, 63)],
            _plan(0),
        )
        return float(cashflow.loc[20, "social_insurance"])

    # Below the minimum the rest counts at the reduced rate.
    assert paid(1_000, childless=True) == pytest.approx(
        0.175 * 1_000 + 0.169 * 318.33 + 0.042 * 1_318.33
    )
    # The first 197.75 EUR are not free, unlike for a pensioner.
    assert paid(2_000, childless=False) == pytest.approx(
        2_000 * (0.175 + 0.036)
    )
    assert paid(9_000, childless=False) == pytest.approx(
        5_812.50 * (0.175 + 0.036)
    )


@pytest.mark.spec("INC-23")
def test_voluntary_member_pays_on_the_etf_gains_of_the_year_before() -> None:
    cashflow = _months(
        _profile(age=60, end_age=63),
        [_asset(AssetType.ETF, 500_000, initial_cost_basis=0)],
        _plan(4_000),
    )
    assert cashflow.loc[1:12, "social_insurance"].tolist() == pytest.approx(
        [_MINIMUM] * 12
    )
    # Without growth, the ETF falls by what is sold, and all of it is gains.
    for age in (61, 62):
        last = (age - 60) * 12
        total = cashflow["total"]
        sold = total.loc[last - 12] - total.loc[last]
        base = (0.7 * sold - 51) / 12
        assert base > 2_000
        assert _year(cashflow, age)["social_insurance"] == pytest.approx(
            12 * base * (0.169 + 0.036)
        )


@pytest.mark.spec("INC-23", "INC-24")
def test_voluntary_member_pays_on_depot_payouts() -> None:
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        500_000,
        avd_payout_option=DepotPayoutOption.LUMP_SUM,
        avd_lump_sum_ratio=0.3,
        avd_payout_start_age=65,
        avd_payout_end_age=85,
    )
    cashflow = _months(
        _profile(age=64),
        [_cash(), depot],
        _plan(0, 1_500),
    )
    monthly, share = 350_000 / 240, 150_000 / 120
    paid = cashflow["social_insurance"]
    assert paid.loc[12] == pytest.approx(_MINIMUM)
    assert paid.loc[13] == pytest.approx(0.205 * monthly)
    assert paid.loc[14:36].tolist() == pytest.approx(
        [0.205 * (monthly + share)] * 23
    )
    # With the state pension the depot is free.
    assert paid.loc[37] == pytest.approx(1_500 * 0.1235)


@pytest.mark.spec("INC-10", "INC-22", "JOB-03")
def test_job_next_to_a_state_pension() -> None:
    year = _year(
        _months(_profile(), [_cash(), _job(1_000, 67, 70)], _plan(500, 1_500)),
        68,
    )
    # Transition range: the employee pays on a reduced base. A pensioner has
    # no claim to sick pay, so the health rate is 16.9%, half of it 8.45%.
    base = _HIGH / (_HIGH - _LOW) * (1_000 - _LOW)
    insurance = 12 * (base * (0.0845 + 0.018) + 1_500 * (0.0875 + 0.036))
    assert year["social_insurance"] == pytest.approx(insurance)
    # Relief for a birth year with the 64th birthday in 2023: 13.6%.
    relief = min(0.136 * 12_000, 646)
    taxable = (12_000 - 1_230) + 18_000 * 0.84 - 102 - 36 - insurance - relief
    assert year["income_tax"] == pytest.approx(_tariff(taxable))


@pytest.mark.spec("INC-11", "INC-23", "JOB-09")
def test_mini_job_costs_only_its_pension_share() -> None:
    profile = _profile(age=60, end_age=62)
    cashflow = _months(profile, [_cash(), _job(600, 60, 70)], _plan(0))
    assert (cashflow["income_tax"] == 0).all()
    # It does not end the voluntary insurance.
    assert cashflow.loc[1:, "social_insurance"].tolist() == pytest.approx(
        [_MINIMUM + 0.036 * 600] * 25
    )


@pytest.mark.spec("INC-20", "BAV-07")
def test_payout_before_retirement_comes_on_top_of_the_salary() -> None:
    """A bAV from 62 on, next to a salary of 50,000 EUR until 65."""
    cashflow = _months(
        _profile(
            current_age_years=61,
            current_age_months=0,
            retirement_age=65,
            end_age=69,
        ),
        [_cash(), _bav(96_000, BAVStrategy.MONTHLY, 62, 70)],
        _plan(0, annual_income=50_000, salary_growth_rate=0.0),
    )
    # Pension 9.3%, health 8.75% (4% of it not deductible) and care 1.8%.
    paid = 50_000 * (0.093 + 0.0875 * 0.96 + 0.018)
    salary = 50_000 - 1_230 - 36 - paid
    insurance = 12 * (0.175 * (1_000 - 197.75) + 0.036 * 1_000)
    taxable = salary + 12_000 - 102 - insurance
    year = _year(cashflow, 63)
    assert year["social_insurance"] == pytest.approx(insurance)
    assert year["income_tax"] == pytest.approx(
        _tariff(taxable) - _tariff(salary)
    )
    assert year["surplus_invested"] == pytest.approx(
        12_000 - year["income_tax"] - insurance
    )
    # Nothing is due without income of the plan.
    assert _year(cashflow, 61)[["income_tax", "social_insurance"]].sum() == 0
    # In retirement the salary is gone: tax-free, but a voluntary member.
    retired = _year(cashflow, 66)
    assert retired["income_tax"] == 0
    assert retired["social_insurance"] == pytest.approx(
        12 * (0.175 * 1_000 + 0.169 * 318.33 + 0.036 * 1_318.33)
    )


@pytest.mark.spec("INC-20", "JOB-04", "JOB-09")
def test_job_before_retirement_comes_on_top_of_a_rising_salary() -> None:
    """At 62 the salary has risen twice, from 50,000 to 60,500 EUR."""
    cashflow = _months(
        _profile(
            current_age_years=60,
            current_age_months=0,
            retirement_age=65,
            end_age=66,
        ),
        [_cash(), _job(1_500, 62, 65)],
        _plan(0, annual_income=50_000, salary_growth_rate=0.1),
    )
    # The salary leaves this room below the ceiling for health and care.
    room = 69_750 - 60_500
    insurance = 18_000 * (0.093 + 0.013) + room * (0.0875 + 0.018)
    salary = 60_500 - 1_230 - 36 - 60_500 * (0.093 + 0.084 + 0.018)
    both = 78_500 - 1_230 - 36 - 78_500 * 0.093 - 69_750 * (0.084 + 0.018)
    year = _year(cashflow, 62)
    assert year["social_insurance"] == pytest.approx(insurance)
    assert year["income_tax"] == pytest.approx(_tariff(both) - _tariff(salary))
    assert year["surplus_invested"] == pytest.approx(
        18_000 - insurance - year["income_tax"]
    )


@pytest.mark.spec("INC-20")
def test_a_salary_of_a_mini_job_does_not_raise_the_tax() -> None:
    year = _year(
        _months(
            _profile(age=62, retirement_age=65, end_age=65),
            [_cash(), _bav(1_500 * 96, BAVStrategy.MONTHLY, 62, 70)],
            _plan(0, annual_income=7_200, salary_growth_rate=0.0),
        ),
        62,
    )
    insurance = 12 * (0.175 * (1_500 - 197.75) + 0.036 * 1_500)
    assert year["social_insurance"] == pytest.approx(insurance)
    assert year["income_tax"] == pytest.approx(
        _tariff(18_000 - 102 - 36 - insurance)
    )


@pytest.mark.spec("INC-21")
def test_a_negative_tax_never_exceeds_the_contributions() -> None:
    """The lump sums alone would save more than a tiny pension costs."""
    year = _year(
        _months(
            _profile(
                filing_status=FilingStatus.MARRIED, partner_income=60_000
            ),
            [_cash()],
            _plan(0, 5),
        ),
        67,
    )
    insurance = 60 * 0.1235
    assert _joint(60_000) - _joint(60_000 - 36 - insurance) > insurance
    assert year["social_insurance"] == pytest.approx(insurance)
    assert year["income_tax"] == pytest.approx(-insurance)


@pytest.mark.parametrize(
    ("age", "pension", "rate"),
    [
        (66, 1_500, 0.093 + 0.013 + 0.0875 + 0.018),
        (67, 1_500, 0.0845 + 0.018),
        (67, 0, 0.093 + 0.013 + 0.0875 + 0.018),
    ],
)
@pytest.mark.spec("INC-10", "INC-22")
def test_a_job_is_free_of_pension_contributions_from_67_with_a_pension(
    age: int, pension: float, rate: float
) -> None:
    cashflow = _months(
        _profile(age=age),
        [_cash(), _job(2_500, age, 70)],
        _plan(0, pension, start_age=age),
    )
    # Starting at 66 lowers the pension by 3.6%.
    gross = pension * (1 - 0.036 * (67 - age))
    assert cashflow.loc[1, "social_insurance"] == pytest.approx(
        2_500 * rate + gross * 0.1235
    )


@pytest.mark.spec("INC-23")
def test_a_mini_job_counts_for_the_care_insurance_of_a_voluntary_member() -> (
    None
):
    cashflow = _months(
        _profile(age=60, end_age=61),
        [_cash(), _vbl(1_000, age=60), _job(600, 60, 70)],
        _plan(0),
    )
    assert cashflow.loc[1, "social_insurance"] == pytest.approx(
        0.175 * 1_000 + 0.169 * 318.33 + 0.036 * 1_600 + 0.036 * 600
    )


@pytest.mark.spec("INC-05", "AVD-02")
def test_depot_refund_belongs_to_the_tax_year_of_the_first_payment() -> None:
    """A contribution year from 61y7m to 62y6m, with retirement at 62."""
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        monthly_contribution=150,
        avd_contribute_after_retirement=True,
    )
    df = forecast_wealth(
        _profile(
            current_age_years=60, current_age_months=6, retirement_age=62
        ),
        [_cash(100_000), depot],
        _plan(0, annual_income=80_000, salary_growth_rate=0.0),
    )
    salary = 80_000 - 1_230 - 36 - 80_000 * 0.093 - 69_750 * (0.084 + 0.018)
    saving = _tariff(salary) - _tariff(salary - 2_340)
    assert saving > 900
    assert df.loc[24, "depot_subsidy"] == pytest.approx(saving)
    # The next one begins in retirement, without a salary.
    assert df.loc[36, "depot_subsidy"] == pytest.approx(540)


@pytest.mark.spec("INC-05", "INC-18", "AVD-04")
def test_depot_refund_is_the_tax_that_the_contribution_saves() -> None:
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        monthly_contribution=150,
        monthly_contribution_growth_rate=0.0,
    )
    profile = _profile(current_age_years=40, current_age_months=0)
    df = forecast_wealth(
        profile,
        [_cash(), depot],
        _plan(0, annual_income=50_000, salary_growth_rate=0.0),
    )
    salary = 50_000 - 1_230 - 36 - 50_000 * (0.093 + 0.084 + 0.018)
    saving = _tariff(salary) - _tariff(salary - 1_800 - 540)
    assert saving - 540 == pytest.approx(183.04, abs=0.01)
    assert df.loc[12, "Cash"] == pytest.approx(saving - 540)
    # Without taxable income there is only the allowance.
    poor = forecast_wealth(profile, [_cash(), depot], _plan(0))
    assert poor.loc[12, "Cash"] == 0
    assert poor.loc[12, "depot_subsidy"] == pytest.approx(540)


@pytest.mark.spec("INC-25")
def test_constant_real_income_keeps_its_rate_with_high_inflation() -> None:
    cashflow = _months(
        _profile(
            age=53,
            end_age=63,
            average_inflation_rate=0.08,
        ),
        [_cash(), _job(3_000, 53, 70)],
        _plan(0),
    )
    insurance = 36_000 * (0.093 + 0.013 + 0.0875 + 0.018)
    deductible = 36_000 * (0.093 + 0.084 + 0.018)
    tax = _tariff(36_000 - 1_230 - 36 - deductible)
    for age in range(53, 63):
        year = _year(cashflow, age)
        gross = year["gross_income"]
        assert year["social_insurance"] / gross == pytest.approx(
            insurance / 36_000
        )
        assert year["income_tax"] / gross == pytest.approx(tax / 36_000)


@pytest.mark.spec("INC-06", "INC-19")
@pytest.mark.parametrize(
    ("start_year", "taxable_share"), [(2026, 0.84), (2036, 0.89)]
)
def test_state_pension_is_taxed_by_the_year_of_its_start(
    start_year: int, taxable_share: float
) -> None:
    """The tax-free amount stays the same while the pension rises."""
    cashflow = _months(
        _profile(start_year=start_year, end_age=71),
        [_cash()],
        _plan(0, 2_500, adjustment_rate=0.04),
    )
    free = (1 - taxable_share) * _year(cashflow, 67)["gross_income"]
    for age in (67, 70):
        gross = _year(cashflow, age)["gross_income"]
        taxable = gross * (1 - 0.0875 - 0.036) - free - 102 - 36
        assert _year(cashflow, age)["income_tax"] == pytest.approx(
            _tariff(taxable)
        )
    assert _year(cashflow, 70)["gross_income"] > 1.08 * 30_000


@pytest.mark.spec("INC-17", "INC-19")
def test_relief_starts_with_the_year_after_the_64th_birthday() -> None:
    cashflow = _months(
        _profile(age=63),
        [_cash(), _vbl(2_000, 63)],
        _plan(0),
    )
    paid = 24_000 * (0.175 + 0.036)
    without = 24_000 - 102 - 36 - paid
    # 65 in 2028: 12.0% and at most 570 EUR.
    assert _year(cashflow, 64)["income_tax"] == pytest.approx(_tariff(without))
    assert _year(cashflow, 65)["income_tax"] == pytest.approx(
        _tariff(without - 570)
    )


@pytest.mark.spec("INC-18")
def test_income_that_starts_in_a_short_first_year() -> None:
    # From 66 years 7 months: five months with VBL only, then the pension.
    cashflow = _months(
        _profile(age=66, current_age_years=66, current_age_months=7),
        [_cash(), _vbl(3_000, 60)],
        _plan(0, 1_500),
    )
    short = cashflow[cashflow["age_years"] == 66]
    assert len(short) == 5
    paid = 3_000 * (0.175 + 0.036)
    # The relief counts from 2025 on, the year of age 65: 13.2%, 627 EUR.
    taxable = 5 * (3_000 - paid) - 102 - 36 - 627
    assert short["income_tax"].sum() == pytest.approx(_tariff(taxable))
    # The next months have a rate of their own.
    assert cashflow.loc[5, "income_tax"] > cashflow.loc[4, "income_tax"]


@pytest.mark.spec("INC-18", "FCST-08")
def test_months_add_up_to_the_tax_of_the_year_in_random_plans() -> None:
    """The tax of every retirement year, from the sums of its months."""
    config = get_config()
    rng = random.Random(23)
    checked = 0
    for _ in range(60):
        profile, assets, plan = without_scenario(*_random_case(rng))
        profile = replace(profile, childless=rng.random() < 0.5)
        # Only a depot has a taxable part that the cashflow does not show.
        # The relief and the tax-free pension have tests of their own.
        assets = [
            a
            for a in assets
            if a.asset_type
            not in (AssetType.ALTERSVORSORGEDEPOT, AssetType.PART_TIME_INCOME)
        ]
        assets.append(_vbl(rng.uniform(0, 6_000), rng.randint(40, 63)))
        assert plan.state_pension is not None
        plan = replace(
            plan,
            state_pension=replace(
                plan.state_pension, current_monthly_amount=0
            ),
        )
        cashflow = _months(profile, assets, plan)
        assert (
            cashflow["income_tax"] <= cashflow["gross_income"] + 1e-6
        ).all()
        young = cashflow[cashflow["retired"] & (cashflow["age_years"] < 64)]
        for _, months in young.groupby("age_years"):
            index = months["price_level"].mean()
            gross = months["gross_income"].sum()
            allowed = min(102 * index, gross)
            taxable = (
                gross - allowed - 36 * index - months["social_insurance"].sum()
            )
            tax = total_tax(max(taxable, 0), config, index=index)
            assert months["income_tax"].sum() == pytest.approx(tax, abs=1e-6)
            checked += tax > 0
    assert checked > 10


@pytest.mark.spec("INC-26")
def test_plans_without_taxable_income_do_not_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exactly the same with the calculation as with all charges at zero."""
    sv = config_without_charges().sv
    rng = random.Random(29)
    cases = []
    for _ in range(25):
        profile, assets, plan = without_scenario(*_random_case(rng))
        free = (AssetType.ETF, AssetType.CASH, AssetType.INVESTMENT)
        assets = [
            a for a in assets if a.asset_type in (*free, AssetType.INHERITANCE)
        ]
        cases.append((profile, assets, replace(plan, state_pension=None)))

    # Before retirement nothing is due, also with the real contributions.
    working = [
        (replace(p, retirement_age=p.end_age), a, w) for p, a, w in cases
    ]
    real = []
    for case in working:
        frame = forecast_wealth(*case).iloc[:-1]
        if "social_insurance" in frame:  # of the last month, in retirement
            assert (frame.pop("social_insurance") == 0).all()
        real.append(frame)
    tax_only = replace(get_config(), sv=sv)
    monkeypatch.setattr("finev.forecast.get_config", lambda: tax_only)
    with_tax = [forecast_wealth(*case) for case in cases]
    nothing = config_without_charges()
    monkeypatch.setattr("finev.forecast.get_config", lambda: nothing)
    for case, frame in zip(cases, with_tax, strict=True):
        pd.testing.assert_frame_equal(
            frame, forecast_wealth(*case), check_exact=True
        )
    for case, frame in zip(working, real, strict=True):
        pd.testing.assert_frame_equal(
            frame, forecast_wealth(*case).iloc[:-1], check_exact=True
        )


@pytest.mark.spec("INC-18", "FCST-08")
def test_the_wealth_frame_shows_all_charges() -> None:
    case = (
        _profile(),
        [_cash(5_000), _vbl(1_000)],
        _plan(1_000, 2_000),
    )
    result = explain_forecast(*case)
    wealth, cashflow = result.wealth, result.cashflow
    assert wealth["taxes"].sum() == pytest.approx(cashflow["income_tax"].sum())
    pd.testing.assert_series_equal(
        wealth["social_insurance"], cashflow["social_insurance"]
    )
    # Without growth, every change of the total is one of these.
    explained = (
        wealth["net_cashflow"] - wealth["taxes"] - wealth["social_insurance"]
    )
    assert wealth["total"].diff().iloc[1:].tolist() == pytest.approx(
        explained.iloc[1:].tolist()
    )


@pytest.mark.spec("INC-22")
def test_wage_uses_up_the_ceiling_before_an_occupational_pension() -> None:
    """The state pension keeps a ceiling of its own (§ 230 SGB V)."""
    cashflow = _months(
        _profile(),
        [_cash(), _job(5_000, 67, 80), _vbl(2_000)],
        _plan(0, 3_000),
    )
    job = 5_000 * (0.0845 + 0.018)
    state = 3_000 * (0.0875 + 0.036)
    occupational = 812.50 * (0.175 + 0.036)
    assert cashflow.loc[5, "social_insurance"] == pytest.approx(
        job + state + occupational
    )


@pytest.mark.spec("INC-11", "INC-22")
def test_mini_jobs_above_the_limit_together_are_insured() -> None:
    def paid(*wages: float) -> float:
        jobs = [
            replace(_job(wage, 60, 70), name=f"Job {number}")
            for number, wage in enumerate(wages)
        ]
        profile = _profile(age=60, end_age=62)
        cashflow = _months(profile, [_cash(), *jobs], _plan(0))
        return float(cashflow.loc[5, "social_insurance"])

    assert paid(300, 303) == pytest.approx(_MINIMUM + 0.036 * 603)
    # 604 EUR: an insured job in the transition range, no voluntary member.
    base = _HIGH / (_HIGH - _LOW) * (604 - _LOW)
    assert paid(300, 304) == pytest.approx(
        base * (0.093 + 0.013 + 0.0875 + 0.018)
    )
