"""Forecast tests for Cash before ETF in every draw (WDR-12).

Without growth, inflation, interest or charges, unless a test sets them, so
every expected value follows from adding up payments. Month 0 is the start
without payments, and month 1 is the first one that pays.
"""

from __future__ import annotations

import random
from typing import Any

import pandas as pd
import pytest
from test_uncertainty import _random_case

from finev.config import get_config
from finev.forecast import _simulate, explain_forecast, forecast_wealth
from finev.models import (
    AllocationStrategy,
    Asset,
    AssetType,
    InvestmentKind,
    UserProfile,
    WithdrawalPlan,
)
from finev.uncertainty import without_scenario

_no_charges = pytest.mark.usefixtures("no_charges")


def _profile(**overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": 60,
        "retirement_age": 60,
        "end_age": 63,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _worker(**overrides: Any) -> UserProfile:
    """Return somebody who retires long after the months of the test."""
    return _profile(**({"current_age_years": 50, "end_age": 61} | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _etf(value: float, **fields: Any) -> Asset:
    return _asset(AssetType.ETF, value, **fields)


def _cash(value: float, **fields: Any) -> Asset:
    return _asset(AssetType.CASH, value, **fields)


def _buffer(value: float, amount: float, **fields: Any) -> Asset:
    return _cash(
        value,
        name="Buffer",
        notgroschen=True,
        notgroschen_target=amount,
        **fields,
    )


def _purchase(price: float, **fields: Any) -> Asset:
    return _asset(
        AssetType.INVESTMENT,
        investment_amount=price,
        investment_age=51,
        **fields,
    )


def _plan(monthly: float) -> WithdrawalPlan:
    return WithdrawalPlan(monthly_withdrawal=monthly)


def _run(
    assets: list[Asset], monthly: float = 0.0, **profile: Any
) -> pd.DataFrame:
    return forecast_wealth(_profile(**profile), assets, _plan(monthly))


def _rows(df: pd.DataFrame, months: slice, *names: str) -> list[list[float]]:
    return df.loc[months, list(names)].to_numpy().tolist()


def _approx(rows: list[list[float]]) -> list[Any]:
    return [pytest.approx(row, abs=1e-8) for row in rows]


@_no_charges
@pytest.mark.spec("WDR-01", "WDR-12", "NOTG-04", "FLOW-02")
def test_example_of_the_spec() -> None:
    result = explain_forecast(
        _profile(),
        [_etf(50_000), _cash(3_000), _buffer(15_500, 15_000)],
        _plan(2_000),
    )

    # Month 1 takes 2,000 of the 3,500 available, by balance.
    assert result.wealth.loc[1, "Cash"] == pytest.approx(3_000 - 12_000 / 7)
    assert result.wealth.loc[1, "Buffer"] == pytest.approx(15_500 - 2_000 / 7)
    paid = _rows(result.cashflow, slice(1, 4), "from_cash", "from_etf")
    assert paid == _approx([[2_000, 0], [1_500, 500], [0, 2_000], [0, 2_000]])
    held = _rows(result.wealth, slice(2, 4), "ETF", "Cash", "Buffer")
    assert held == _approx(
        [[49_500, 0, 15_000], [47_500, 0, 15_000], [45_500, 0, 15_000]]
    )


@_no_charges
@pytest.mark.spec("WDR-04", "WDR-12", "TAX-02")
def test_only_the_etf_part_is_grossed_up() -> None:
    """A month that starts with Cash, with part of the allowance left.

    Half of the ETF is gain, 70% of it taxable, so 35% of a sale. The buffer
    earns 100 EUR a month, which the next month spends first.
    """
    config = get_config()
    assert config.etf.steuerfreibetrag_euro == 1_000
    result = explain_forecast(
        _profile(),
        [
            _etf(100_000, initial_cost_basis=50_000),
            _buffer(12_000, 12_000, annual_gain_rate=(1 + 1 / 120) ** 12 - 1),
        ],
        _plan(2_000),
    )
    flows = result.cashflow

    # Month 1: 35% of 2,000 are 700, inside the allowance. The interest uses
    # another 100 after the sale, so 200 are left.
    assert flows.loc[1, "sale_tax"] == 0
    assert result.wealth.loc[1, "ETF"] == pytest.approx(98_000)
    # Month 2: 100 from the buffer, 1,900 net from the ETF. The sale S pays
    # 26.375% on 35% of S less 200: S - 0.26375 * (0.35 * S - 200) = 1,900.
    sale = (1_900 - 0.26375 * 200) / (1 - 0.26375 * 0.35)
    assert flows.loc[2, "from_cash"] == pytest.approx(100)
    assert flows.loc[2, "from_etf"] == pytest.approx(sale)
    assert flows.loc[2, "sale_tax"] == pytest.approx(sale - 1_900)
    assert result.wealth.loc[2, "ETF"] == pytest.approx(98_000 - sale)
    # Month 3: the allowance is used up, so 35% of the sale are taxed, and the
    # interest of month 2 was taxed as well.
    interest = 100 * (1 - 0.26375)
    sale = (2_000 - interest) / (1 - 0.26375 * 0.35)
    assert flows.loc[3, "from_cash"] == pytest.approx(interest)
    assert flows.loc[3, "from_etf"] == pytest.approx(sale)
    assert flows.loc[3, "sale_tax"] == pytest.approx(sale - 2_000 + interest)


@_no_charges
@pytest.mark.spec("WDR-12", "TAX-01")
def test_no_gain_and_no_allowance_is_used_while_cash_pays() -> None:
    states = _simulate(
        _profile(),
        [_etf(100_000, initial_cost_basis=0.0), _cash(12_000)],
        _plan(1_000),
    )
    seen = [
        (state.capital_income, state.remaining_allowance, state.taxes)
        for _, state, _ in states
    ]
    assert seen[1:13] == [(0, 1_000, 0)] * 12
    # Then the ETF, which is all gain, pays: 70% of 1,000 are taxable.
    assert seen[13] == pytest.approx((700, 300, 0))


@_no_charges
@pytest.mark.spec("WDR-12", "INV-01")
def test_a_purchase_before_retirement_takes_cash_first() -> None:
    df = forecast_wealth(
        _worker(), [_etf(10_000), _cash(3_000), _purchase(5_000)]
    )
    assert _rows(df, slice(11, 12), "ETF", "Cash") == _approx(
        [[10_000, 3_000], [8_000, 0]]
    )


@_no_charges
@pytest.mark.spec("WDR-12", "INV-01")
def test_a_purchase_in_retirement_takes_cash_first() -> None:
    house = _purchase(5_000)
    df = forecast_wealth(
        _worker(retirement_age=50, end_age=52),
        [_etf(10_000), _cash(3_000), house],
    )
    assert _rows(df, slice(11, 12), "ETF", "Cash") == _approx(
        [[10_000, 3_000], [8_000, 0]]
    )


@_no_charges
@pytest.mark.spec("WDR-12", "INV-02")
def test_loan_payments_take_cash_first() -> None:
    loan = _purchase(
        10_000,
        investment_kind=InvestmentKind.LONG_TERM,
        investment_interest_rate=0.0,
        investment_monthly_payment=700,
    )
    df = forecast_wealth(_worker(), [_etf(10_000), _cash(1_000), loan])
    # The first payment is due in the month after the purchase in month 12.
    assert _rows(df, slice(12, 15), "ETF", "Cash") == _approx(
        [[10_000, 1_000], [10_000, 300], [9_600, 0], [8_900, 0]]
    )


@_no_charges
@pytest.mark.spec("WDR-12", "DEBT-04")
def test_debt_is_repaid_from_cash_first() -> None:
    # The savings of 12 * 800 miss the price by 1,000. Month 13 repays 800
    # of it with all it has, and Cash alone pays the last 200.
    df = forecast_wealth(
        _worker(),
        [
            _etf(0, monthly_contribution=500),
            _cash(0, monthly_contribution=300),
            _purchase(12 * 800 + 1_000),
        ],
    )
    assert _rows(df, slice(12, 14), "ETF", "Cash", "total") == _approx(
        [[0, 0, -1_000], [0, 0, -200], [500, 100, 600]]
    )


@_no_charges
@pytest.mark.spec("WDR-12", "AVD-08")
def test_the_depot_contribution_in_retirement_takes_cash_first() -> None:
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        monthly_contribution=150,
        avd_contribute_after_retirement=True,
        name="Depot",
    )
    df = _run([_etf(10_000), _cash(200), depot])
    assert _rows(df, slice(1, 3), "ETF", "Cash", "Depot") == _approx(
        [[10_000, 50, 150], [9_900, 0, 300], [9_750, 0, 450]]
    )


@_no_charges
@pytest.mark.spec("WDR-12")
def test_assets_of_one_type_share_by_available_balance() -> None:
    df = _run(
        [
            _etf(6_000, name="X"),
            _cash(3_000, name="A"),
            _etf(2_000, name="Y"),
            _cash(1_000, name="B"),
            _buffer(15_000, 13_000),
        ],
        monthly=3_000,
    )
    # Cash holds 3,000 + 1,000 + 2,000, enough for exactly two months.
    names = ("A", "B", "Buffer", "X", "Y")
    assert _rows(df, slice(1, 3), *names) == _approx(
        [
            [1_500, 500, 14_000, 6_000, 2_000],
            [0, 0, 13_000, 6_000, 2_000],
            [0, 0, 13_000, 3_750, 1_250],
        ]
    )


@_no_charges
@pytest.mark.spec("WDR-12", "NOTG-06")
def test_a_growing_buffer_amount_ends_the_cash_payments() -> None:
    result = explain_forecast(
        _profile(),
        [
            _etf(10_000),
            _buffer(
                12_500,
                12_000,
                notgroschen_keep_inflation=True,
                notgroschen_inflation_rate=0.1,
            ),
        ],
        _plan(100),
    )
    # In month 3 the amount is 12,000 * 1.1^(3/12), and 12,300 are left.
    last = 12_300 - 12_000 * 1.1**0.25
    assert 10 < last < 11
    assert _rows(
        result.cashflow, slice(1, 4), "from_cash", "from_etf"
    ) == _approx([[100, 0], [100, 0], [last, 100 - last], [0, 100]])


@_no_charges
@pytest.mark.spec("WDR-12", "NOTG-05")
def test_the_refill_comes_from_the_etf_although_cash_is_left() -> None:
    df = _run(
        [
            _etf(10_000),
            _cash(1_000),
            _buffer(5_000, 8_000, monthly_contribution=200),
        ],
        monthly=600,
    )
    # Cash pays 600 and then the last 400. The ETF pays every refill.
    assert _rows(df, slice(1, 3), "ETF", "Cash", "Buffer") == _approx(
        [[9_800, 400, 5_200], [9_400, 0, 5_400], [8_600, 0, 5_600]]
    )


@_no_charges
@pytest.mark.spec("WDR-01", "WDR-12")
def test_borrowing_starts_after_cash_and_etf_are_used_up() -> None:
    result = explain_forecast(
        _profile(),
        [_etf(1_000), _cash(1_000), _buffer(5_000, 5_000)],
        _plan(1_500),
    )
    assert _rows(
        result.cashflow, slice(1, 3), "from_cash", "from_etf", "borrowed"
    ) == _approx([[1_000, 500, 0], [0, 500, 1_000], [0, 0, 1_500]])
    assert (result.wealth["Buffer"] == 5_000).all()


@pytest.mark.spec("WDR-12", "INC-23")
def test_the_insurance_follows_the_later_gains() -> None:
    """A voluntary member lives on Cash for a year, then on an ETF."""
    minimum = 1_318.33 * (0.169 + 0.036)
    result = explain_forecast(
        _profile(
            current_age_years=59,
            current_age_months=11,
            end_age=63,
            start_year=2026,
        ),
        [
            _etf(500_000, initial_cost_basis=0.0),
            _cash(12 * (3_000 + minimum)),
        ],
        _plan(3_000),
    )
    paid = result.cashflow["social_insurance"]
    etf = result.wealth["ETF"]
    # The gains of a year count in the next one. There are none in the first
    # year, so the second one costs the minimum, too.
    assert etf.loc[12] == pytest.approx(500_000)
    assert paid.loc[1:24].tolist() == pytest.approx([minimum] * 24)
    # The second year sells only gains, 70% taxable, less 51 EUR.
    counted = (0.7 * (etf.loc[12] - etf.loc[24]) - 51) / 12
    assert counted > 1_318.33
    assert paid.loc[25:36].tolist() == pytest.approx(
        [counted * (0.169 + 0.036)] * 12
    )


@pytest.mark.spec("WDR-12")
def test_no_random_plan_sells_an_etf_while_it_holds_free_cash() -> None:
    rng = random.Random(3)
    mixed = 0
    for _ in range(60):
        profile, assets, plan = without_scenario(*_random_case(rng))
        previous = None
        for params, state, age in _simulate(
            profile, assets, plan, records_flows=True
        ):
            flows = state.flows
            # Growth is the last step that changes Cash after a draw.
            free = sum(
                state.balances[i] / (1 + params.monthly_rates[i])
                for i in params.cash_indices
            )
            if flows.from_etf > 0.01:
                assert free < 0.01, (previous, age)
                mixed += flows.from_cash > 0.01
            previous = age
    assert mixed > 10


@pytest.mark.spec("WDR-12", "FCST-04")
def test_cash_first_is_the_only_strategy() -> None:
    assert list(AllocationStrategy) == ["cash_first"]
    assert WithdrawalPlan().allocation_strategy == "cash_first"
