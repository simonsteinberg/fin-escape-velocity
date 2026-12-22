"""Forecast tests for the buffer amount of a Notgroschen.

Without growth, inflation, interest or tax, unless a test sets them, so every
expected value follows from adding up payments. Month 0 is the start without
payments. In retirement from the start, month 1 is the first one that pays.
"""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest
from test_uncertainty import _random_case

from finev.config import get_config
from finev.forecast import _apply_growth, _simulate, forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    InvestmentKind,
    UserProfile,
    WithdrawalPlan,
)
from finev.uncertainty import without_scenario

pytestmark = pytest.mark.usefixtures("no_charges")


def _profile(**overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": 60,
        "retirement_age": 60,
        "end_age": 63,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _buffer(
    value: float, amount: float, saving: float = 0.0, **fields: Any
) -> Asset:
    return _asset(
        AssetType.CASH,
        value,
        monthly_contribution=saving,
        notgroschen=True,
        notgroschen_target=amount,
        **({"name": "Buffer"} | fields),
    )


def _run(
    assets: list[Asset], monthly: float = 0.0, **profile: Any
) -> pd.DataFrame:
    return forecast_wealth(
        _profile(**profile), assets, WithdrawalPlan(monthly_withdrawal=monthly)
    )


@pytest.mark.spec("NOTG-04")
def test_withdrawals_stop_at_the_amount() -> None:
    result = _run([_buffer(12_500, 10_000)], monthly=1_000)

    assert result["Buffer"].iloc[:5].tolist() == pytest.approx(
        [12_500, 11_500, 10_500, 10_000, 10_000]
    )
    # The rest of the need is borrowed.
    assert result["total"].iloc[4] == pytest.approx(8_500)


@pytest.mark.spec("NOTG-04")
def test_only_the_excess_is_spent_before_the_etf() -> None:
    assets = [_asset(AssetType.ETF, 10_000), _buffer(10_500, 10_000)]

    result = _run(assets, monthly=300)

    assert result["Buffer"].iloc[1:4].tolist() == pytest.approx(
        [10_200, 10_000, 10_000]
    )
    assert result["ETF"].iloc[1:4].tolist() == pytest.approx(
        [10_000, 9_900, 9_600]
    )


@pytest.mark.spec("NOTG-04")
def test_tax_is_grossed_up_for_what_the_excess_leaves_open() -> None:
    config = get_config()
    # The excess of 20,000 pays first. The ETF, which is all gain, is sold
    # for the other 30,000 and for the tax on this sale.
    assets = [
        _asset(AssetType.ETF, 100_000, initial_cost_basis=0.0),
        _buffer(1_020_000, 1_000_000),
    ]

    month = _run(assets, monthly=50_000).iloc[1]

    sold = 100_000 - month["ETF"]
    assert month["Buffer"] == pytest.approx(1_000_000)
    taxable = (
        sold * config.etf.taxable_share - config.etf.steuerfreibetrag_euro
    )
    assert month["taxes"] == pytest.approx(
        taxable * config.capital_gains_tax_rate
    )
    assert sold - month["taxes"] == pytest.approx(30_000)


@pytest.mark.spec("NOTG-04")
def test_a_purchase_stops_at_the_amount() -> None:
    car = _asset(
        AssetType.INVESTMENT, investment_amount=5_000, investment_age=61
    )

    month = _run([_buffer(12_000, 10_000), car]).iloc[12]

    assert month["Buffer"] == pytest.approx(10_000)
    assert month["total"] == pytest.approx(7_000)


@pytest.mark.spec("NOTG-04")
def test_loan_payments_stop_at_the_amount() -> None:
    loan = _asset(
        AssetType.INVESTMENT,
        investment_kind=InvestmentKind.LONG_TERM,
        investment_amount=5_000,
        investment_age=61,
        investment_monthly_payment=800,
    )

    result = _run([_buffer(11_000, 10_000), loan])

    assert result["Buffer"].iloc[12:16].tolist() == pytest.approx(
        [11_000, 10_200, 10_000, 10_000]
    )


@pytest.mark.spec("NOTG-04")
def test_debt_is_repaid_from_the_excess_only() -> None:
    car = _asset(
        AssetType.INVESTMENT, investment_amount=7_200, investment_age=61
    )

    # 6,000 of the contributions are above the amount when the car is due, so
    # 1,200 are borrowed. The next contributions of 500 repay them.
    result = _run([_buffer(10_000, 10_000, 500), car], retirement_age=63)

    assert result["Buffer"].iloc[11:16].tolist() == pytest.approx(
        [15_500, 10_000, 10_000, 10_000, 10_300]
    )
    assert result["total"].iloc[12:16].tolist() == pytest.approx(
        [8_800, 9_300, 9_800, 10_300]
    )


@pytest.mark.spec("NOTG-04")
def test_a_depot_contribution_stops_at_the_amount() -> None:
    depot = _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        name="Depot",
        monthly_contribution=100.0,
        avd_contribute_after_retirement=True,
    )

    # The payout of the depot needs an ETF or regular Cash asset.
    assets = [_asset(AssetType.ETF), _buffer(10_150, 10_000), depot]
    result = _run(assets, end_age=90)

    assert result["Buffer"].iloc[1:4].tolist() == pytest.approx(
        [10_050, 10_000, 10_000]
    )
    assert result["Depot"].iloc[1:4].tolist() == pytest.approx([100, 150, 150])


@pytest.mark.spec("NOTG-04")
def test_a_balance_below_the_amount_is_never_drawn() -> None:
    car = _asset(
        AssetType.INVESTMENT, investment_amount=5_000, investment_age=61
    )

    result = _run([_buffer(4_000, 10_000), car], monthly=100)

    assert result["Buffer"].tolist() == pytest.approx([4_000] * len(result))


@pytest.mark.parametrize("keep_inflation", [False, True])
@pytest.mark.spec("NOTG-07")
def test_an_amount_of_zero_protects_nothing(keep_inflation: bool) -> None:
    buffer_ = _buffer(
        12_500,
        0,
        500,
        notgroschen_keep_inflation=keep_inflation,
        notgroschen_inflation_rate=0.05,
        annual_gain_rate=0.02,
    )
    cash = replace(buffer_, notgroschen=False)
    etf = _asset(AssetType.ETF, 12_500)

    result = _run([etf, buffer_], monthly=2_000, retirement_age=61)

    pd.testing.assert_frame_equal(
        result, _run([etf, cash], monthly=2_000, retirement_age=61)
    )
    assert result["Buffer"].iloc[-1] == pytest.approx(0)


@pytest.mark.spec("NOTG-01")
def test_a_buffer_with_an_amount_receives_no_inheritance() -> None:
    estate = _asset(
        AssetType.INHERITANCE,
        inheritance_gross_amount=50_000,
        inheritance_age=61,
    )
    assets = [_buffer(4_000, 10_000), _asset(AssetType.CASH, 10), estate]

    month = _run(assets).iloc[12]

    assert month["Buffer"] == pytest.approx(4_000)
    assert month["Cash"] == pytest.approx(50_010)


@pytest.mark.spec("NOTG-05")
def test_refill_moves_the_contribution_and_stops_at_the_amount() -> None:
    assets = [
        _asset(AssetType.ETF, 50_000),
        _asset(AssetType.CASH, 50_000),
        _asset(AssetType.BAV, 50_000, bav_retirement_age=90),
        _buffer(9_000, 10_000, 400),
    ]

    result = _run(assets)

    assert result["Buffer"].iloc[:6].tolist() == pytest.approx(
        [9_000, 9_400, 9_800, 10_000, 10_000, 10_000]
    )
    # Only the ETF pays, and nothing is lost or reported as spending.
    assert result["ETF"].iloc[5] == pytest.approx(49_000)
    assert result["Cash"].iloc[5] == pytest.approx(50_000)
    assert result["bAV"].iloc[5] == pytest.approx(50_000)
    assert result["total"].tolist() == pytest.approx([159_000] * len(result))
    assert result["net_cashflow"].tolist() == pytest.approx([0] * len(result))


@pytest.mark.spec("NOTG-05")
def test_only_the_tax_of_a_refill_lowers_wealth() -> None:
    assets = [
        _asset(AssetType.ETF, 200_000, initial_cost_basis=0.0),
        _buffer(0, 10_000, 10_000),
    ]

    month = _run(assets).iloc[1]

    assert month["Buffer"] == pytest.approx(10_000)
    assert month["taxes"] > 0
    assert month["ETF"] == pytest.approx(190_000 - month["taxes"])
    assert month["total"] == pytest.approx(200_000 - month["taxes"])
    assert month["net_cashflow"] == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize(
    ("cost_basis", "etf", "buffer"),
    [(10_000, 0, 10_000), (0, 10_000, 0)],
)
@pytest.mark.spec("NOTG-05")
def test_refill_is_skipped_if_etfs_cannot_cover_it_after_tax(
    cost_basis: float, etf: float, buffer: float
) -> None:
    # The Cash could cover the tax, but only the ETFs pay for a refill.
    assets = [
        _asset(AssetType.ETF, 10_000, initial_cost_basis=cost_basis),
        _asset(AssetType.CASH, 90_000),
        _buffer(0, 20_000, 10_000),
    ]

    month = _run(assets).iloc[1]

    assert month["ETF"] == pytest.approx(etf)
    assert month["Buffer"] == pytest.approx(buffer)
    assert month["Cash"] == pytest.approx(90_000)


@pytest.mark.parametrize("keep_inflation", [False, True])
@pytest.mark.spec("NOTG-05")
def test_without_a_contribution_nothing_is_refilled(
    keep_inflation: bool,
) -> None:
    buffer_ = _buffer(
        5_000,
        10_000,
        notgroschen_keep_inflation=keep_inflation,
        notgroschen_inflation_rate=0.05,
    )

    result = _run([_asset(AssetType.ETF, 50_000), buffer_])

    assert result["Buffer"].tolist() == pytest.approx([5_000] * len(result))


@pytest.mark.spec("NOTG-05")
def test_refill_uses_the_last_working_months_contribution() -> None:
    # The second working year pays 110. Later years would pay 121 and more.
    buffer_ = _buffer(0, 50_000, 100, monthly_contribution_growth_rate=0.1)

    balance = _run(
        [_asset(AssetType.ETF, 50_000), buffer_], retirement_age=62
    )["Buffer"]

    assert balance.diff().iloc[23:].tolist() == pytest.approx([110] * 14)


@pytest.mark.spec("NOTG-05")
def test_nothing_is_refilled_before_retirement() -> None:
    result = _run(
        [_asset(AssetType.ETF, 50_000), _buffer(0, 10_000, 100)],
        retirement_age=62,
    )

    assert result["Buffer"].iloc[23] == pytest.approx(2_300)
    assert result["ETF"].iloc[23] == pytest.approx(50_000)
    assert result["ETF"].iloc[24] == pytest.approx(49_900)


@pytest.mark.parametrize(
    ("keep_inflation", "rate"), [(True, 0.05), (False, 0)]
)
@pytest.mark.spec("NOTG-06")
def test_the_amount_grows_only_with_the_inflation_adaption(
    keep_inflation: bool, rate: float
) -> None:
    buffer_ = _buffer(
        10_000,
        10_000,
        1_000,
        notgroschen_keep_inflation=keep_inflation,
        notgroschen_inflation_rate=0.05,
    )

    balance = _run([_asset(AssetType.ETF, 50_000), buffer_])["Buffer"]

    assert balance.iloc[12] == pytest.approx(10_000 * (1 + rate))
    assert balance.iloc[36] == pytest.approx(10_000 * (1 + rate) ** 3)


@pytest.mark.spec("NOTG-06")
def test_the_amount_grows_from_the_forecast_start() -> None:
    buffer_ = _buffer(
        20_000,
        10_000,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.05,
    )

    # Two working years pass before the first withdrawal.
    result = _run([buffer_], monthly=50_000, retirement_age=62)

    assert result["Buffer"].iloc[24] == pytest.approx(10_000 * 1.05**2)


@pytest.mark.spec("NOTG-04")
def test_random_plans_never_draw_below_the_amount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before_growth: list[float] = []

    def spy(params: Any, state: Any) -> None:
        ((index, _),) = params.notgroschen_indices
        before_growth.append(state.balances[index])
        _apply_growth(params, state)

    monkeypatch.setattr("finev.forecast._apply_growth", spy)
    rng = random.Random(3)
    drawn = 0
    for _ in range(60):
        profile, assets, plan = without_scenario(*_random_case(rng))
        amount = rng.uniform(1_000, 40_000)
        index = [asset.name for asset in assets].index("Buffer")
        assets[index] = buffer_ = replace(
            assets[index],
            notgroschen_target=amount,
            notgroschen_keep_inflation=False,
            monthly_contribution=rng.choice([0.0, 200.0]),
        )
        before_growth.clear()
        opening = buffer_.current_value
        for month, (_, state, _) in enumerate(
            _simulate(profile, assets, plan)
        ):
            if month > 0:
                closing = before_growth[month - 1]
                assert closing >= min(opening, amount) - 1e-6
                drawn += closing < opening
            opening = state.balances[index]
    assert drawn > 100
