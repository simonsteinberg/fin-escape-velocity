"""Forecast tests for income that a month does not need.

Without growth, inflation, interest and tax unless a test sets them, so every
expected value follows from adding up payments. Month 0 is the start without
payments; the plans start in retirement, so month 1 is the first one that pays.
"""

from __future__ import annotations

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
    StatePension,
    UserProfile,
    WithdrawalPlan,
)

UNINVESTED = "uninvested_income"


def _profile(**overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": 67,
        "retirement_age": 67,
        "end_age": 70,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _bav(value: float, rate: float, **fields: Any) -> Asset:
    return _asset(
        AssetType.BAV,
        value,
        annual_gain_rate=rate,
        bav_strategy=BAVStrategy.INCOME,
        bav_retirement_age=67,
        **fields,
    )


def _estate(amount: float, age: int) -> Asset:
    """Return an inheritance below every allowance, so without tax."""
    return _asset(
        AssetType.INHERITANCE,
        inheritance_gross_amount=amount,
        inheritance_age=age,
    )


def _plan(monthly: float, pension: float = 0.0) -> WithdrawalPlan:
    return WithdrawalPlan(
        monthly_withdrawal=monthly,
        state_pension=StatePension(
            current_monthly_amount=pension,
            start_age=67,
            adjustment_rate=0.0,
            tax_rate=0.0,
        ),
    )


#: One income of 2,300 EUR in month 1, from each source.
_INCOMES: dict[str, tuple[list[Asset], WithdrawalPlan]] = {
    "state pension": ([], _plan(2_000, pension=2_300)),
    "VBLklassik": (
        [
            _asset(
                AssetType.VBL_KLASSIK,
                vbl_monthly_pension=2_300,
                vbl_start_age=67,
                vbl_tax_rate=0.0,
            )
        ],
        _plan(2_000),
    ),
    "part-time income": (
        [
            _asset(
                AssetType.PART_TIME_INCOME,
                job_monthly_income=2_300,
                job_start_age=67,
                job_end_age=70,
            )
        ],
        _plan(2_000),
    ),
    # Month 1 has to be a birthday month for an inheritance.
    "inheritance": ([_estate(2_300, 67)], _plan(2_000)),
    "depot": (
        [
            _asset(
                AssetType.ALTERSVORSORGEDEPOT,
                215 * 2_300,
                avd_payout_start_age=67,
                avd_payout_end_age=85,
                avd_payout_tax_rate=0.0,
            )
        ],
        _plan(2_000),
    ),
}


@pytest.mark.parametrize("source", _INCOMES)
@pytest.mark.spec("WDR-06")
def test_surplus_goes_to_the_etfs_by_weight(source: str) -> None:
    income, plan = _INCOMES[source]
    df = forecast_wealth(
        _profile(
            current_age_years=66 if source == "inheritance" else 67,
            current_age_months=11 if source == "inheritance" else 0,
            retirement_age=66,
        ),
        [
            _asset(AssetType.ETF, 30_000, name="A"),
            _asset(AssetType.ETF, 10_000, name="B"),
            _asset(AssetType.CASH, 5_000),
            *income,
        ],
        plan,
    )

    assert df.loc[1, ["A", "B", "Cash"]].tolist() == pytest.approx(
        [30_225, 10_075, 5_000]
    )
    # A depot payout was the user's own money before, so only what is spent
    # leaves the wealth. Any other income arrives from outside.
    expected = -2_000 if source == "depot" else 300
    assert df.loc[1, "net_cashflow"] == pytest.approx(expected)


@pytest.mark.spec("WDR-06")
def test_surplus_goes_to_cash_without_an_etf_but_never_to_a_buffer() -> None:
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.ETF, 9_000, active=False),
            _asset(AssetType.CASH, 1_000),
            _asset(AssetType.CASH, 1_000, name="Buffer", notgroschen=True),
        ],
        _plan(2_000, pension=2_300),
    )
    assert df.loc[1, ["ETF", "Cash", "Buffer"]].tolist() == pytest.approx(
        [0, 1_300, 1_000]
    )


@pytest.mark.spec("WDR-06")
def test_surplus_repays_debt_before_it_is_invested() -> None:
    # The car leaves 1,000 EUR of debt. Two and a half months of 400 EUR pay
    # it back, and only then the ETF grows.
    car = _asset(
        AssetType.INVESTMENT,
        investment_kind=InvestmentKind.ONE_TIME,
        investment_amount=1_400,
        investment_age=67,
    )
    df = forecast_wealth(
        _profile(current_age_years=66, current_age_months=11),
        [_asset(AssetType.ETF), car],
        _plan(100, pension=500),
    )
    # Month 1 invests 400 EUR, then the car takes them and 1,000 EUR of debt.
    assert df["total"].iloc[1:5].tolist() == pytest.approx(
        [-1_000, -600, -200, 200]
    )
    assert df["ETF"].iloc[1:5].tolist() == pytest.approx([0, 0, 0, 200])


@pytest.mark.spec("WDR-07")
def test_surplus_without_a_target_is_reported_and_left_out() -> None:
    df = forecast_wealth(
        _profile(),
        [_asset(AssetType.CASH, 1_000, notgroschen=True)],
        _plan(2_000, pension=2_300),
    )
    assert df[UNINVESTED].tolist() == pytest.approx([0] + [300] * 36)
    assert set(df["total"]) == {1_000}
    assert set(df["net_cashflow"]) == {0}


@pytest.mark.spec("WDR-07", "CONT-01")
def test_income_before_retirement_without_a_target_is_reported() -> None:
    df = forecast_wealth(
        _profile(retirement_age=70),
        [_asset(AssetType.CASH, notgroschen=True), _estate(5_000, 68)],
        _plan(0, pension=500),
    )
    assert df[UNINVESTED].iloc[[1, 12, 35]].tolist() == [500, 5_500, 500]
    assert set(df["total"]) == {0}


@pytest.mark.spec("WDR-06", "WDR-07")
def test_surplus_without_a_target_still_repays_debt() -> None:
    # Eleven months of 100 EUR living costs without income leave 1,100 EUR of
    # debt by the month before 67; then 300 EUR a month remain.
    df = forecast_wealth(
        _profile(current_age_years=66, retirement_age=66),
        [_asset(AssetType.CASH, notgroschen=True)],
        _plan(100, pension=400),
    )
    assert df["total"].iloc[11:17].tolist() == pytest.approx(
        [-1_100, -800, -500, -200, 0, 0]
    )
    assert df[UNINVESTED].iloc[11:17].tolist() == pytest.approx(
        [0, 0, 0, 0, 100, 300]
    )
    assert df["net_cashflow"].iloc[12:17].tolist() == pytest.approx(
        [300, 300, 300, 200, 0]
    )


@pytest.mark.parametrize("pension", [0, 2_000, 2_300])
@pytest.mark.spec("WDR-07")
def test_the_column_is_absent_without_such_income(pension: float) -> None:
    df = forecast_wealth(
        _profile(), [_asset(AssetType.CASH, 1_000)], _plan(2_000, pension)
    )
    assert UNINVESTED not in df


@pytest.mark.spec("BAV-04", "BAV-02")
def test_bav_income_pays_living_costs() -> None:
    """Wealth follows a closed formula that uses no engine code.

    Cash and bAV are drawn by weight and nothing else moves, so the bAV stays
    a third of the wealth W. Each month: W -> W * (1 + g) - 1,000, where g is
    a third of the monthly net gain rate.
    """

    def end_wealth(rate: float) -> float:
        df = forecast_wealth(
            _profile(),
            [_asset(AssetType.CASH, 200_000), _bav(100_000, rate)],
            _plan(1_000),
        )
        return float(df["total"].iloc[-1])

    net = 1 - get_config().capital_gains_tax_rate
    g = (1.05 ** (1 / 12) - 1) * net / 3
    expected = (300_000 - 1_000 / g) * (1 + g) ** 36 + 1_000 / g

    assert end_wealth(0.0) == pytest.approx(264_000)
    assert end_wealth(0.05) == pytest.approx(expected)
    assert expected > 273_000


@pytest.mark.spec("BAV-04", "WDR-06")
def test_bav_income_beyond_the_need_is_invested() -> None:
    df = forecast_wealth(
        _profile(),
        [_asset(AssetType.ETF, 1_000), _bav(120_000, 0.12)],
        _plan(100),
    )
    gain = 120_000 * (1.12 ** (1 / 12) - 1)
    tax = gain * get_config().capital_gains_tax_rate
    row = df.loc[1]
    assert row["bAV"] == pytest.approx(120_000)
    assert row["taxes"] == pytest.approx(tax)
    assert row["ETF"] == pytest.approx(1_000 + gain - tax - 100)
    assert row["net_cashflow"] == pytest.approx(gain - tax - 100)


@pytest.mark.spec("BAV-04")
def test_bav_pays_the_gain_of_the_balance_before_the_withdrawal() -> None:
    df = forecast_wealth(_profile(), [_bav(120_000, 0.12)], _plan(5_000))
    net_gain = (
        120_000
        * (1.12 ** (1 / 12) - 1)
        * (1 - get_config().capital_gains_tax_rate)
    )
    assert df.loc[1, "bAV"] == pytest.approx(120_000 - (5_000 - net_gain))


@pytest.mark.spec("INH-01")
def test_inheritance_in_retirement_first_pays_that_month() -> None:
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.ETF, 50_000),
            _asset(AssetType.CASH, 50_000),
            _estate(10_000, 68),
        ],
        _plan(1_000),
    )
    before, month = df.loc[11], df.loc[12]
    # Nothing is drawn; the other 9,000 EUR go to the ETF, not to Cash.
    assert month["ETF"] - before["ETF"] == pytest.approx(9_000)
    assert month["Cash"] == pytest.approx(before["Cash"])
    assert month["net_cashflow"] == pytest.approx(9_000)


@pytest.mark.parametrize("need", [0, 1_000, 40_000])
@pytest.mark.spec("AVD-09", "WDR-06")
def test_one_time_payment_in_retirement_first_pays_that_month(
    need: float,
) -> None:
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        100_000,
        avd_payout_option=DepotPayoutOption.LUMP_SUM,
        avd_lump_sum_ratio=0.3,
        avd_lump_sum_tax_rate=0.0,
        avd_payout_tax_rate=0.0,
        avd_payout_start_age=67,
        avd_payout_end_age=85,
    )
    df: pd.DataFrame = forecast_wealth(
        _profile(), [_asset(AssetType.ETF, 50_000), depot], _plan(need)
    )
    # 215 instalments share the 70,000 EUR that stay in the depot.
    paid_out = 30_000 + 70_000 / 215
    assert df.loc[1, "ETF"] == pytest.approx(50_000 + paid_out - need)
