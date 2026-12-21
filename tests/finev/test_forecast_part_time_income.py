"""Forecast tests for part-time income."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest

from finev.forecast import forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.uncertainty import scenario_total


def _profile(**overrides: Any) -> UserProfile:
    """Return a retiree aged 60 without inflation and debt interest."""
    fields: dict[str, Any] = {
        "current_age_years": 60,
        "retirement_age": 60,
        "end_age": 65,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _job(monthly: float, start: int, end: int, **fields: Any) -> Asset:
    return _asset(
        AssetType.PART_TIME_INCOME,
        job_monthly_income=monthly,
        job_start_age=start,
        job_end_age=end,
        **fields,
    )


def _cash(value: float = 100_000.0) -> Asset:
    return _asset(AssetType.CASH, value)


def _paid_months(df: pd.DataFrame) -> list[int]:
    return df.index[df["net_cashflow"] != 0].tolist()


@pytest.mark.parametrize(
    ("start", "end", "months"),
    [
        (62, 63, range(24, 36)),
        # Already running, or due right now: paid from month 1.
        (50, 61, range(1, 12)),
        (60, 61, range(1, 12)),
        # Beyond the end of the plan, whose last month is 60.
        (64, 80, range(48, 61)),
        (65, 80, range(60, 61)),
        (66, 80, []),
        (40, 60, []),
    ],
)
@pytest.mark.spec("JOB-01")
def test_income_is_paid_from_start_until_the_month_before_the_end(
    start: int, end: int, months: range
) -> None:
    df = forecast_wealth(_profile(), [_cash(0), _job(100, start, end)])

    assert _paid_months(df) == list(months)
    assert df["total"].iloc[-1] == pytest.approx(100 * len(months))


@pytest.mark.spec("JOB-01")
def test_start_age_counts_from_the_birthday() -> None:
    # At 60 years and 5 months, the 61st birthday is seven months away.
    df = forecast_wealth(
        _profile(current_age_months=5), [_cash(0), _job(100, 61, 62)]
    )

    assert _paid_months(df) == list(range(7, 19))


@pytest.mark.parametrize(
    ("income", "after_a_year"),
    [(500, 82_000), (2_000, 100_000), (2_300, 103_600)],
)
@pytest.mark.spec("JOB-03", "JOB-06")
def test_income_covers_living_costs_first(
    income: float, after_a_year: float
) -> None:
    df = forecast_wealth(
        _profile(),
        [_cash(), _job(income, 60, 65)],
        WithdrawalPlan(monthly_withdrawal=2_000),
    )

    assert df["Cash"].iloc[12] == pytest.approx(after_a_year)
    assert df["net_cashflow"].iloc[1] == pytest.approx(income - 2_000)
    assert df["taxes"].sum() == 0


@pytest.mark.spec("JOB-03", "JOB-06")
def test_surplus_repays_debt_then_goes_to_the_etf_then_to_cash() -> None:
    # Eleven months of 1,000 EUR are borrowed until 61. From then on, 5,000 EUR
    # a month are left over: two months and 1,000 EUR of the third repay the
    # debt, and the other 4,000 EUR go to the assets.
    plan = WithdrawalPlan(monthly_withdrawal=1_000)
    job = _job(6_000, 61, 65)
    etf, cash = _asset(AssetType.ETF), _cash(0)

    with_etf = forecast_wealth(_profile(), [cash, etf, job], plan)
    without_etf = forecast_wealth(_profile(), [cash, job], plan)

    for df in (with_etf, without_etf):
        assert df["total"].iloc[11:15].tolist() == pytest.approx(
            [-11_000, -6_000, -1_000, 4_000]
        )
    assert with_etf["ETF"].iloc[12:15].tolist() == pytest.approx([0, 0, 4_000])
    assert with_etf["Cash"].iloc[14] == 0
    assert without_etf["Cash"].iloc[14] == pytest.approx(4_000)


@pytest.mark.spec("JOB-03")
def test_surplus_is_split_across_the_etfs_by_balance() -> None:
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.ETF, 30_000, name="A"),
            _asset(AssetType.ETF, 10_000, name="B"),
            _cash(5_000),
            _job(400, 60, 65),
        ],
    )

    row = df.iloc[1]
    assert [row["A"], row["B"], row["Cash"]] == pytest.approx(
        [30_300, 10_100, 5_000]
    )


@pytest.mark.spec("JOB-03")
def test_income_covers_what_the_pensions_leave_open() -> None:
    pension = StatePension(
        current_monthly_amount=1_200,
        start_age=67,
        tax_rate=0.0,
        adjustment_rate=0.0,
    )
    profile = _profile(current_age_years=67, retirement_age=67, end_age=70)

    def cash_after_a_month(need: float) -> float:
        df = forecast_wealth(
            profile,
            [_cash(), _job(1_000, 67, 70)],
            WithdrawalPlan(monthly_withdrawal=need, state_pension=pension),
        )
        return float(df["Cash"].iloc[1])

    assert cash_after_a_month(2_500) == pytest.approx(99_700)
    assert cash_after_a_month(2_000) == pytest.approx(100_200)
    # A pension beyond the need is spent; the income is still credited whole.
    assert cash_after_a_month(1_000) == pytest.approx(101_000)


@pytest.mark.parametrize(
    ("income", "cash", "cashflow"),
    [
        # Need 1,500, payout 1,000: the assets pay 200 EUR.
        (300, -200, -1_200),
        # The payout covers the last 700 EUR, and its other 300 are credited.
        (800, 300, -700),
        # The income covers everything, and both surpluses are credited.
        (1_600, 1_100, 100),
    ],
)
@pytest.mark.spec("JOB-03", "JOB-06")
def test_depot_payout_covers_what_the_income_leaves_open(
    income: float, cash: float, cashflow: float
) -> None:
    # 18 years until 85 are 216 months, but month 0 pays nothing: 215 payouts.
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        215_000,
        name="Depot",
        avd_payout_start_age=67,
        avd_payout_end_age=85,
        avd_payout_tax_rate=0.0,
    )
    df = forecast_wealth(
        _profile(current_age_years=67, retirement_age=67, end_age=70),
        [_cash(), depot, _job(income, 67, 70)],
        WithdrawalPlan(monthly_withdrawal=1_500),
    )

    assert df["Cash"].iloc[1] == pytest.approx(100_000 + cash)
    assert df["net_cashflow"].iloc[1] == pytest.approx(cashflow)


@pytest.mark.spec("JOB-04", "JOB-06")
def test_income_before_retirement_goes_to_the_best_etf_in_full() -> None:
    df = forecast_wealth(
        _profile(current_age_years=50, end_age=61),
        [
            _asset(AssetType.ETF, 10_000, name="Weak"),
            _asset(AssetType.ETF, 1_000, name="Best", annual_gain_rate=1e-9),
            _cash(5_000),
            _job(700, 50, 55),
        ],
        WithdrawalPlan(monthly_withdrawal=2_000),
    )

    row = df.iloc[1]
    assert [row["Weak"], row["Best"], row["Cash"]] == pytest.approx(
        [10_000, 1_700, 5_000]
    )
    assert row["net_cashflow"] == pytest.approx(700)


@pytest.mark.spec("JOB-03", "JOB-04")
def test_income_across_the_retirement_date() -> None:
    # Retirement at 61: eleven months earn 500 EUR in full. Then the same
    # 500 EUR lower the living costs of 800 EUR until 62.
    df = forecast_wealth(
        _profile(retirement_age=61),
        [_cash(10_000), _job(500, 60, 62)],
        WithdrawalPlan(monthly_withdrawal=800),
    )

    assert df["Cash"].iloc[[11, 12, 23, 24]].tolist() == pytest.approx(
        [15_500, 15_200, 11_900, 11_100]
    )


@pytest.mark.spec("JOB-02")
def test_income_rises_with_inflation_like_the_living_costs() -> None:
    profile = _profile(average_inflation_rate=0.10)
    covered = forecast_wealth(
        profile,
        [_cash(), _job(1_000, 60, 66)],
        WithdrawalPlan(monthly_withdrawal=1_000),
    )
    alone = forecast_wealth(profile, [_cash(0), _job(1_000, 60, 66)])

    assert covered["Cash"].tolist() == pytest.approx([100_000] * 61)
    assert alone["net_cashflow"].iloc[[12, 24]].tolist() == pytest.approx(
        [1_100, 1_210]
    )


@pytest.mark.spec("JOB-02", "SCEN-02")
def test_scenario_uses_its_own_inflation() -> None:
    def totals(rate: float) -> pd.Series:
        return forecast_wealth(
            _profile(average_inflation_rate=rate), assets, plan
        )["total"]

    assets = [_cash(), _job(1_000, 60, 63)]
    plan = WithdrawalPlan(monthly_withdrawal=1_500)
    profile = _profile(
        average_inflation_rate=0.02,
        scenario={"average_inflation_rate": 0.04},
    )

    scenario = scenario_total(profile, assets, plan)

    assert scenario is not None
    assert scenario.tolist() == pytest.approx(totals(0.04).tolist())


@pytest.mark.spec("JOB-02", "SCEN-02")
def test_scenario_income_and_ages_of_a_job() -> None:
    plain = _job(1_000, 60, 63)
    moved = replace(
        plain,
        scenario={
            "job_monthly_income": 500.0,
            "job_start_age": 61,
            "job_end_age": 62,
        },
    )
    plan = WithdrawalPlan(monthly_withdrawal=1_500)

    scenario = scenario_total(_profile(), [_cash(), moved], plan)

    assert scenario is not None
    expected = forecast_wealth(_profile(), [_cash(), _job(500, 61, 62)], plan)[
        "total"
    ]
    assert scenario.tolist() == pytest.approx(expected.tolist())


@pytest.mark.spec("JOB-05")
def test_overlapping_incomes_add_up() -> None:
    df = forecast_wealth(
        _profile(),
        [
            _cash(0),
            _job(300, 60, 62, name="First"),
            _job(200, 61, 63, name="Second"),
        ],
    )

    cashflow = df["net_cashflow"].iloc[[1, 11, 12, 23, 24, 35, 36]].tolist()
    assert cashflow == pytest.approx([300, 300, 500, 500, 200, 200, 0])


@pytest.mark.spec("JOB-05")
def test_income_has_no_column_and_an_inactive_one_no_effect() -> None:
    plan = WithdrawalPlan(monthly_withdrawal=1_000)
    without = forecast_wealth(_profile(), [_cash()], plan)
    active = forecast_wealth(_profile(), [_cash(), _job(500, 60, 65)], plan)

    assert list(active.columns) == list(without.columns)
    assert active["total"].iloc[-1] > without["total"].iloc[-1]
    # The second hidden row is invalid, but never blocks the forecast.
    for start, end in ((60, 65), (65, 60)):
        hidden = _job(500, start, end, active=False)
        pd.testing.assert_frame_equal(
            forecast_wealth(_profile(), [_cash(), hidden], plan), without
        )


@pytest.mark.spec("JOB-06")
def test_wealth_changes_by_income_minus_living_costs() -> None:
    # Runs through working life, debt, surplus and the end of both incomes.
    df = forecast_wealth(
        _profile(current_age_years=58, end_age=70),
        [
            _cash(2_000),
            _asset(AssetType.ETF),
            _job(400, 59, 64, name="First"),
            _job(2_500, 62, 66, name="Second"),
        ],
        WithdrawalPlan(monthly_withdrawal=1_000),
    )

    expected = [
        (400 if 12 <= month < 72 else 0)
        + (2_500 if 48 <= month < 96 else 0)
        - (1_000 if month >= 24 else 0)
        for month in range(1, 145)
    ]
    assert df["total"].min() < 0 < df["total"].iloc[95]
    assert df["total"].diff().iloc[1:].tolist() == pytest.approx(expected)
    assert df["net_cashflow"].iloc[1:].tolist() == pytest.approx(expected)


@pytest.mark.parametrize(
    ("job", "message"),
    [
        (_job(-1, 60, 65), "monthly income must be non-negative"),
        (_job(math.nan, 60, 65), "monthly income must be a finite"),
        (_job(math.inf, 60, 65), "monthly income must be a finite"),
        (_job(100, -1, 65), "start age must be non-negative"),
        (_job(100, 65, 65), r"end age \(65\) must be greater"),
        (_job(100, 66, 65), r"end age \(65\) must be greater"),
    ],
)
@pytest.mark.spec("JOB-07")
def test_invalid_income_is_refused(job: Asset, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        forecast_wealth(_profile(), [_cash(), job])


@pytest.mark.parametrize(
    "other",
    [
        _asset(AssetType.CASH, 1_000, notgroschen=True),
        _asset(AssetType.ETF, 1_000, active=False),
        _asset(AssetType.BAV, 1_000, bav_strategy=BAVStrategy.INCOME),
    ],
)
@pytest.mark.spec("JOB-07")
def test_income_without_an_asset_to_receive_it_is_refused(
    other: Asset,
) -> None:
    with pytest.raises(ValueError, match="part-time income requires"):
        forecast_wealth(_profile(), [other, _job(100, 60, 65)])

    # Nothing is paid in these cases, so nothing can get lost.
    forecast_wealth(_profile(), [other, _job(0, 60, 65)])
    forecast_wealth(_profile(), [other, _job(100, 40, 60)])
    forecast_wealth(_profile(), [other, _job(100, 66, 70)])
    # The income ends in month 1, the first one that could pay it.
    forecast_wealth(
        _profile(current_age_months=11), [other, _job(100, 50, 61)]
    )
