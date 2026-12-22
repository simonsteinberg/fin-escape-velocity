"""Tests for the payout of a bAV.

Every expected value is worked out from the entered figures, not with engine
code. The tax rates are 16% for a monthly payout and 30% for all at once.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from finev.config import get_config
from finev.forecast import (
    borrows_for_living_costs,
    explain_forecast,
    forecast_wealth,
)
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)

UNINVESTED = "uninvested_income"
MONTHLY = BAVStrategy.MONTHLY
LUMP_SUM = BAVStrategy.LUMP_SUM


def _profile(**overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": 66,
        "current_age_months": 11,
        "retirement_age": 67,
        "end_age": 90,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _bav(value: float, option: BAVStrategy = MONTHLY, **fields: Any) -> Asset:
    return _asset(AssetType.BAV, value, bav_strategy=option, **fields)


def _etf(value: float = 0.0) -> Asset:
    return _asset(AssetType.ETF, value)


def _plan(monthly: float) -> WithdrawalPlan:
    return WithdrawalPlan(monthly_withdrawal=monthly)


def _month(df: pd.DataFrame, years: int, months: int = 0) -> pd.Series:
    """Return the row at an age."""
    rows = df[(df["age_years"] == years) & (df["age_months"] == months)]
    return rows.iloc[0]


@pytest.mark.spec("BAV-07")
def test_the_configured_rates() -> None:
    rates = get_config().bav
    assert rates.auszahlung_steuersatz == 0.16
    assert rates.einmalzahlung_steuersatz == 0.30


@pytest.mark.spec("BAV-05", "BAV-07", "BAV-04")
def test_monthly_payout_without_growth() -> None:
    # 216 months lie between 67 and 85: 216,000 / 216 = 1,000 gross and
    # 840 net. The living costs of 500 leave 340 for the ETF.
    df = forecast_wealth(_profile(), [_bav(216_000), _etf()], _plan(500))

    assert df["bAV"].iloc[:4].tolist() == pytest.approx(
        [216_000, 215_000, 214_000, 213_000]
    )
    assert df["taxes"].iloc[1:217].tolist() == pytest.approx([160] * 216)
    assert df["net_cashflow"].iloc[1:].tolist() == pytest.approx(
        [-500] * (len(df) - 1)
    )
    assert df["ETF"].iloc[216] == pytest.approx(216 * 340)
    assert _month(df, 84, 11)["bAV"] == 0
    assert _month(df, 84, 10)["bAV"] == pytest.approx(1_000)
    assert _month(df, 85)["taxes"] == 0
    assert _month(df, 85)["ETF"] == pytest.approx(216 * 340 - 500)


@pytest.mark.parametrize("rate", [0.05, 0.0, -0.05])
@pytest.mark.parametrize("end_age", [68, 77, 85])
@pytest.mark.spec("BAV-05")
def test_monthly_payout_is_reviewed_and_ends_at_zero(
    rate: float, end_age: int
) -> None:
    bav = _bav(100_000, annual_gain_rate=rate, bav_payout_end_age=end_age)
    df = forecast_wealth(_profile(), [bav, _etf()])

    growth = (1 + rate) ** (1 / 12)
    months = (end_age - 67) * 12
    payouts = []
    # Month 0 is only the start, so the balance has not grown before month 1.
    balance = 100_000.0
    for month in range(months):
        if month % 12 == 0:
            fixed = balance / (months - month)
        paid = balance if month == months - 1 else min(fixed, balance)
        payouts.append(paid)
        balance = (balance - paid) * growth
    gross = df["taxes"].iloc[1 : months + 1] / 0.16
    assert gross.tolist() == pytest.approx(payouts)
    assert (df["bAV"].iloc[months:] == 0).all()
    assert (df["bAV"] >= 0).all()


@pytest.mark.spec("BAV-06", "BAV-07", "BAV-04")
def test_everything_at_once_in_retirement() -> None:
    # 100,000 less 30% are 70,000. The month needs 2,000, the ETF gets 68,000.
    df = forecast_wealth(
        _profile(), [_bav(100_000, LUMP_SUM), _etf(10_000)], _plan(2_000)
    )

    row = df.loc[1]
    assert row["bAV"] == 0
    assert row["taxes"] == pytest.approx(30_000)
    assert row["ETF"] == pytest.approx(78_000)
    assert row["net_cashflow"] == pytest.approx(-2_000)
    assert (df["bAV"].iloc[1:] == 0).all()
    assert df.loc[2, "taxes"] == 0


@pytest.mark.spec("BAV-06", "BAV-08")
def test_everything_at_once_before_retirement() -> None:
    # The user works until 70. At 67 the ETFs get the 70,000 by weight.
    assets = [
        _bav(100_000, LUMP_SUM),
        _etf(30_000),
        replace(_etf(10_000), name="Second"),
        _asset(AssetType.CASH, 5_000),
    ]
    df = forecast_wealth(_profile(retirement_age=70), assets, _plan(1_000))

    row = df.loc[1]
    assert row[["bAV", "ETF", "Second", "Cash"]].tolist() == pytest.approx(
        [0, 82_500, 27_500, 5_000]
    )
    assert row["taxes"] == pytest.approx(30_000)
    # It only moves inside the wealth, like a depot payout.
    assert row["net_cashflow"] == pytest.approx(0)
    assert row["total"] == pytest.approx(145_000 - 30_000)


@pytest.mark.spec("BAV-08", "BAV-05")
def test_monthly_payout_before_retirement_repays_debt_first() -> None:
    # The purchase at 66 is borrowed. The payout of 840 net repays it first.
    df = forecast_wealth(
        _profile(current_age_years=65, retirement_age=70),
        [
            _bav(216_000),
            _asset(AssetType.CASH),
            _asset(
                AssetType.INVESTMENT,
                investment_amount=1_000,
                investment_age=66,
            ),
        ],
    )
    first = 13
    assert df["Cash"].iloc[first : first + 3].tolist() == pytest.approx(
        [0, 680, 1_520]
    )
    assert df["total"].iloc[first - 1] == pytest.approx(215_000)
    assert (df["net_cashflow"].iloc[first:] == 0).all()


@pytest.mark.parametrize("option", list(BAVStrategy))
@pytest.mark.spec("BAV-08", "CONT-01")
def test_contributions_end_at_the_payout_or_at_retirement(
    option: BAVStrategy,
) -> None:
    bav = _bav(1_000, option, monthly_contribution=100)
    start = {"current_age_years": 60, "current_age_months": 0}

    # Works until 70: 83 payments fall before 67, none in or after that month.
    working = forecast_wealth(
        _profile(**start, retirement_age=70), [bav, _etf()]
    )
    assert _month(working, 66, 11)["bAV"] == pytest.approx(1_000 + 8_300)
    rate = 0.16 if option == MONTHLY else 0.30
    assert working["taxes"].sum() == pytest.approx(9_300 * rate)
    assert _month(working, 67)["net_cashflow"] == 0
    # Retires at 62: 23 payments, then the balance waits for the payout.
    retired = forecast_wealth(
        _profile(**start, retirement_age=62), [bav, _etf()]
    )
    assert _month(retired, 61, 11)["bAV"] == pytest.approx(3_300)
    assert _month(retired, 66, 11)["bAV"] == pytest.approx(3_300)


@pytest.mark.spec("BAV-05", "FCST-02", "FCST-06")
def test_the_balance_grows_until_the_payout() -> None:
    profile = _profile(current_age_years=65, current_age_months=0)
    fast = _bav(100_000, annual_gain_rate=0.12)
    df = forecast_wealth(profile, [fast, _etf()])
    assert df.loc[12, "bAV"] == pytest.approx(112_000)
    # The default rate is 2%.
    default = replace(fast, annual_gain_rate=None)
    df = forecast_wealth(profile, [default, _etf()])
    assert df.loc[12, "bAV"] == pytest.approx(102_000)
    assert (df["taxes"].iloc[:24] == 0).all()


@pytest.mark.parametrize("option", list(BAVStrategy))
@pytest.mark.spec("BAV-03")
def test_nothing_else_draws_from_a_bav(option: BAVStrategy) -> None:
    """Living costs, a purchase, a loan and a depot run next to a locked bAV.

    The payout starts at 70. Until then everything else is borrowed.
    """
    assets = [
        _bav(200_000, option, bav_retirement_age=70),
        _asset(AssetType.CASH, 1_000),
        _asset(
            AssetType.INVESTMENT, investment_amount=5_000, investment_age=68
        ),
        _asset(
            AssetType.ALTERSVORSORGEDEPOT,
            monthly_contribution=100,
            avd_contribute_after_retirement=True,
            avd_payout_start_age=70,
        ),
    ]
    df = forecast_wealth(_profile(), assets, _plan(1_000))

    assert (df["bAV"].iloc[:37] == 200_000).all()
    held = df["bAV"] + df["Cash"] + df["Altersvorsorgedepot"]
    # 36 months of 1,000 and the purchase, less what Cash held.
    assert (held - df["total"]).loc[36] == pytest.approx(40_000)
    # During the payout the balance falls by the payout alone.
    paid = -df["bAV"].diff().loc[37:]
    rate = 0.16 if option == MONTHLY else 0.30
    assert paid.sum() == pytest.approx(200_000)
    tax = (df["taxes"].loc[37:]).sum()
    assert tax == pytest.approx(200_000 * rate, abs=1_000)


@pytest.mark.spec("BAV-03", "RET-01")
def test_a_plan_that_needs_the_locked_bav_does_not_work() -> None:
    """The retirement search does not count on the bAV before its age."""
    assets = [_bav(500_000), _asset(AssetType.CASH, 23_000)]
    plan = _plan(1_000)
    early = _profile(current_age_years=60, retirement_age=65, end_age=80)
    assert borrows_for_living_costs(early, assets, plan)
    # The 23 months from 65 years 1 month on fit into the Cash.
    assert not borrows_for_living_costs(
        replace(early, retirement_age=66), assets, plan
    )


@pytest.mark.spec("BAV-04", "WDR-06")
def test_the_payout_is_used_after_the_pension_and_before_the_job() -> None:
    result = explain_forecast(
        _profile(),
        [
            _bav(216_000),
            _etf(),
            _asset(
                AssetType.PART_TIME_INCOME,
                job_monthly_income=700,
                job_start_age=67,
                job_end_age=70,
            ),
        ],
        WithdrawalPlan(
            monthly_withdrawal=1_500,
            state_pension=StatePension(
                current_monthly_amount=500,
                start_age=67,
                tax_rate=0.0,
                adjustment_rate=0.0,
            ),
        ),
    )
    flows = result.cashflow.loc[1]
    assert flows["state_pension"] == pytest.approx(500)
    assert flows["bav_payout"] == pytest.approx(840)
    assert flows["part_time_income"] == pytest.approx(160)
    assert flows["surplus_invested"] == pytest.approx(540)
    # Only the job brings money from outside; the payout leaves the wealth.
    assert flows["income_added"] == pytest.approx(540)
    row = result.wealth.loc[1]
    assert row["net_cashflow"] == pytest.approx(540 - 840)
    assert row["total"] == pytest.approx(216_000 - 1_000 + 540)


@pytest.mark.parametrize("retirement_age", [67, 70])
@pytest.mark.spec("BAV-04", "WDR-07")
def test_a_payout_without_a_target_is_reported_and_leaves_the_wealth(
    retirement_age: int,
) -> None:
    # Net 70,000. In retirement 500 of it pay for the living costs.
    result = explain_forecast(
        _profile(retirement_age=retirement_age),
        [_bav(100_000, LUMP_SUM)],
        _plan(500),
    )
    used = 500 if retirement_age == 67 else 0
    row, flows = result.wealth.loc[1], result.cashflow.loc[1]
    assert row[UNINVESTED] == pytest.approx(70_000 - used)
    assert flows["uninvested_payout"] == pytest.approx(70_000 - used)
    assert flows["bav_payout"] == pytest.approx(used)
    assert row["total"] == pytest.approx(0)
    # The user receives all of it, spent or not.
    assert row["net_cashflow"] == pytest.approx(-70_000)


@pytest.mark.spec("BAV-04", "WDR-07")
def test_other_income_repays_debt_before_a_payout_does() -> None:
    # Debt 300 from a purchase in month 12. Then 200 of pension surplus and
    # 840 of payout arrive: 740 have no asset, all of it payout.
    pension = StatePension(
        current_monthly_amount=200,
        start_age=67,
        tax_rate=0.0,
        adjustment_rate=0.0,
    )
    result = explain_forecast(
        _profile(retirement_age=70),
        [
            _bav(204_000, bav_retirement_age=68),
            _asset(
                AssetType.INVESTMENT, investment_amount=300, investment_age=67
            ),
        ],
        WithdrawalPlan(state_pension=pension),
    )
    flows = result.cashflow
    assert flows.loc[2, "income_added"] == pytest.approx(200)
    assert flows.loc[3, "income_added"] == pytest.approx(100)
    assert flows.loc[13, UNINVESTED] == pytest.approx(1_040)
    assert flows.loc[13, "uninvested_payout"] == pytest.approx(840)


@pytest.mark.spec("BAV-09")
def test_a_running_monthly_payout_goes_on_with_the_remaining_months() -> None:
    # At 75 years 0 months, 119 payouts are left until 85.
    profile = _profile(current_age_years=75, current_age_months=0)
    df = forecast_wealth(profile, [_bav(119_000), _etf()])
    assert df["taxes"].iloc[1:121].tolist() == pytest.approx([160] * 119 + [0])
    assert df["bAV"].iloc[118] == pytest.approx(1_000)
    assert df["bAV"].iloc[119] == 0


@pytest.mark.parametrize(
    ("age", "option"),
    [
        (75, LUMP_SUM),
        (84, LUMP_SUM),
        # No month is left for a monthly payout.
        (85, MONTHLY),
        (88, MONTHLY),
    ],
)
@pytest.mark.spec("BAV-09")
def test_no_balance_stays_locked_after_its_payout_age(
    age: int, option: BAVStrategy
) -> None:
    df = forecast_wealth(
        _profile(current_age_years=age), [_bav(10_000, option), _etf()]
    )
    assert df.loc[1, "taxes"] == pytest.approx(3_000)
    assert df.loc[1, "ETF"] == pytest.approx(7_000)
    assert (df["bAV"].iloc[1:] == 0).all()


@pytest.mark.spec("BAV-09")
def test_the_last_month_before_the_end_age_is_still_a_monthly_payout() -> None:
    profile = _profile(current_age_years=84, current_age_months=10)
    df = forecast_wealth(profile, [_bav(10_000), _etf()])
    assert df["taxes"].iloc[1:3].tolist() == pytest.approx([1_600, 0])


@pytest.mark.spec("BAV-05", "BAV-06")
def test_several_bavs_pay_out_on_their_own() -> None:
    assets = [
        _bav(216_000, name="A"),
        _bav(50_000, LUMP_SUM, name="B"),
        _bav(48_000, name="C", bav_retirement_age=68, bav_payout_end_age=70),
        _bav(0, name="Empty"),
        _bav(0, LUMP_SUM, name="Empty at once"),
        _bav(9_000, name="Off", active=False),
        _etf(),
    ]
    df = forecast_wealth(_profile(), assets)
    assert df.loc[1, "ETF"] == pytest.approx(840 + 35_000)
    assert df.loc[12, "ETF"] == pytest.approx(12 * 840 + 35_000)
    assert df.loc[13, "ETF"] == pytest.approx(13 * 840 + 35_000 + 1_680)
    # Between two reviews each contract keeps its own instalment.
    assert df.loc[20, "ETF"] == pytest.approx(20 * 840 + 35_000 + 8 * 1_680)
    assert df.loc[37, "C"] == 0
    assert (df["Off"] == 0).all()
    assert df["ETF"].iloc[-1] == pytest.approx(
        0.84 * (216_000 + 48_000) + 35_000
    )


@pytest.mark.spec("BAV-05")
def test_the_plan_is_that_of_a_depot() -> None:
    """Same start, end, growth and tax rate give the same months."""
    ages = {"annual_gain_rate": 0.04, "name": "Plan"}
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        80_000,
        avd_payout_option=DepotPayoutOption.MONTHLY,
        **ages,
    )
    profile, plan = _profile(), _plan(300)
    a = forecast_wealth(profile, [depot, _etf()], plan)
    b = forecast_wealth(profile, [_bav(80_000, **ages), _etf()], plan)
    pd.testing.assert_frame_equal(a[b.columns], b)
