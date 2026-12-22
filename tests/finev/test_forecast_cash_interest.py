"""The tax on the interest of Cash, checked against own arithmetic.

Most plans have a rate of exactly 1% a month, so 80,000 EUR earn 800 EUR in
the first month and pass the yearly allowance of 1,000 EUR in the second.
"""

from __future__ import annotations

from typing import Any

import pytest

from finev import forecast as engine
from finev.cashflow import (
    SOURCES,
    monthly_reconciliation,
    yearly_funding,
    yearly_reconciliation,
)
from finev.forecast import explain_forecast, forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)

#: 25% and 5.5% of it.
_RATE = 0.26375
#: Annual rate that is 1% a month.
_ONE_PERCENT = 1.01**12 - 1

_no_charges = pytest.mark.usefixtures("no_charges")


def _profile(**overrides: Any) -> UserProfile:
    """Return a person whose first month is the 60th birthday, retired."""
    fields: dict[str, Any] = {
        "current_age_years": 59,
        "current_age_months": 11,
        "retirement_age": 60,
        "end_age": 63,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _asset(kind: AssetType, value: float = 0.0, **fields: Any) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(asset_type=kind, current_value=value, **(defaults | fields))


def _cash(value: float, **fields: Any) -> Asset:
    fields = {"annual_gain_rate": _ONE_PERCENT} | fields
    return _asset(AssetType.CASH, value, **fields)


def _locked(value: float) -> Asset:
    """Return a Notgroschen below its amount, which no draw can touch."""
    return _cash(value, notgroschen=True, notgroschen_target=10 * value)


@_no_charges
@pytest.mark.parametrize("retirement_age", [60, 62])
@pytest.mark.parametrize("notgroschen", [False, True])
@pytest.mark.spec("TAX-01", "TAX-04", "TAX-05")
def test_interest_above_the_allowance_is_taxed(
    retirement_age: int, notgroschen: bool
) -> None:
    cash = _cash(80_000, notgroschen=notgroschen, notgroschen_target=80_000.0)
    wealth = forecast_wealth(
        _profile(retirement_age=retirement_age), [cash], None
    )
    # Month 1: 800 EUR, all of it below the allowance.
    # Month 2: 808 EUR, of which 200 EUR are still free.
    second = 80_800 + 808 - 608 * _RATE
    # Month 3: nothing is free any more.
    third = second * (1 + 0.01 * (1 - _RATE))
    assert wealth.loc[1:3, "Cash"].tolist() == pytest.approx(
        [80_800, second, third]
    )
    assert wealth.loc[1:3, "taxes"].tolist() == pytest.approx(
        [0, 160.36, 0.01 * second * _RATE]
    )
    # The birthday brings a new allowance: the interest is free again, and
    # 1,000 EUR are used up in the month after.
    before = wealth.loc[12, "Cash"]
    assert wealth.loc[13, "Cash"] == pytest.approx(before * 1.01)
    assert wealth.loc[13, "taxes"] == 0
    assert wealth.loc[14, "taxes"] == pytest.approx(
        (before * 0.01 * 2.01 - 1_000) * _RATE
    )
    # It is no spending.
    assert (wealth["net_cashflow"] == 0).all()


@_no_charges
@pytest.mark.spec("TAX-04")
def test_interest_below_the_allowance_is_free() -> None:
    # 1.9% of 50,000 EUR are 950 EUR a year.
    wealth = forecast_wealth(
        _profile(end_age=61), [_cash(50_000, annual_gain_rate=0.019)], None
    )
    assert (wealth["taxes"] == 0).all()
    assert wealth.loc[12, "Cash"] == pytest.approx(50_950)


@_no_charges
@pytest.mark.spec("TAX-04", "TAX-05")
def test_interest_and_sales_share_the_allowance() -> None:
    cashflow = explain_forecast(
        _profile(),
        [
            _asset(AssetType.ETF, 500_000, initial_cost_basis=0),
            _locked(80_000),
        ],
        WithdrawalPlan(monthly_withdrawal=1_000),
    ).cashflow
    # Month 1: the sale comes first. 70% of 1,000 EUR are taxable, so 300 EUR
    # of the allowance are left for 800 EUR of interest.
    first = cashflow.loc[1]
    assert first["sale_tax"] == 0
    assert first["interest_tax"] == pytest.approx(500 * _RATE)
    # Month 2: nothing is left for the sale.
    second = cashflow.loc[2]
    assert second["sale_tax"] == pytest.approx(
        1_000 / (1 - 0.7 * _RATE) - 1_000
    )
    assert second["interest_tax"] == pytest.approx(
        (80_800 - 500 * _RATE) * 0.01 * _RATE
    )
    assert second["taxes"] == pytest.approx(
        second["sale_tax"] + second["interest_tax"]
    )


@_no_charges
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.spec("TAX-04")
def test_accounts_bear_the_tax_by_their_interest(reverse: bool) -> None:
    accounts = [_cash(60_000, name="Large"), _cash(20_000, name="Small")]
    wealth = forecast_wealth(
        _profile(), accounts[::-1] if reverse else accounts, None
    )
    # The 160.36 EUR of the first test, three quarters and one quarter.
    assert wealth.loc[2, "Large"] == pytest.approx(60_000 * 1.01**2 - 120.27)
    assert wealth.loc[2, "Small"] == pytest.approx(20_000 * 1.01**2 - 40.09)


@_no_charges
@pytest.mark.spec("TAX-04")
def test_negative_interest_is_not_taxed_and_not_offset() -> None:
    losing = _cash(80_000, name="Loss", annual_gain_rate=0.99**12 - 1)
    alone = forecast_wealth(_profile(), [losing], None)
    assert (alone["taxes"] == 0).all()
    assert alone.loc[12, "Loss"] == pytest.approx(80_000 * 0.99**12)

    both = forecast_wealth(_profile(), [losing, _cash(80_000)], None)
    assert both.loc[2, "taxes"] == pytest.approx(160.36)
    assert both.loc[12, "Loss"] == pytest.approx(80_000 * 0.99**12)


@_no_charges
@pytest.mark.spec("TAX-04")
def test_only_the_growth_of_cash_is_taxed() -> None:
    wealth = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.ETF, 500_000, annual_gain_rate=_ONE_PERCENT),
            _asset(
                AssetType.BAV,
                500_000,
                annual_gain_rate=_ONE_PERCENT,
                bav_strategy=BAVStrategy.LUMP_SUM,
                bav_retirement_age=67,
            ),
            _cash(500_000, name="Closed", active=False),
        ],
        None,
    )
    assert (wealth["taxes"] == 0).all()
    assert wealth.loc[12, "ETF"] == pytest.approx(500_000 * 1.01**12)


@_no_charges
@pytest.mark.spec("TAX-05", "FLOW-01", "FLOW-08", "FLOW-14")
def test_the_tax_has_its_own_line_and_is_no_need() -> None:
    result = explain_forecast(
        _profile(),
        [
            _asset(AssetType.ETF, 500_000, initial_cost_basis=0),
            _locked(80_000),
        ],
        WithdrawalPlan(monthly_withdrawal=1_000),
    )
    cashflow = result.cashflow
    # The growth is the interest before tax.
    opening = result.wealth["Cash"].shift().iloc[1:]
    assert cashflow["growth"].iloc[1:].tolist() == pytest.approx(
        (opening * 0.01).tolist()
    )
    monthly = monthly_reconciliation(cashflow)
    assert monthly["interest_tax"].tolist() == pytest.approx(
        (-cashflow["interest_tax"].iloc[1:]).tolist()
    )
    assert monthly["taxes_on_sales"].tolist() == pytest.approx(
        (-cashflow["sale_tax"].iloc[1:]).tolist()
    )
    assert monthly["difference"].abs().max() < 1e-6
    year = yearly_funding(cashflow).loc[61]
    assert year["interest_tax"] > 100
    assert year["need"] == pytest.approx(1_000 + year["sale_tax"])
    assert year[list(SOURCES)].sum() == pytest.approx(year["need"])


@_no_charges
@pytest.mark.spec("FLOW-08")
def test_a_tax_that_is_not_booked_is_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    step = engine._apply_growth

    def unbooked(params: Any, state: Any) -> None:
        taxes = state.taxes
        step(params, state)
        state.taxes = taxes
        state.flows.interest_tax = 0.0

    monkeypatch.setattr(engine, "_apply_growth", unbooked)
    result = explain_forecast(_profile(), [_cash(80_000)], None)
    monthly = monthly_reconciliation(result.cashflow)
    assert monthly.loc[1:2, "difference"].tolist() == pytest.approx(
        [0, -160.36], abs=1e-6
    )
    assert yearly_reconciliation(result.cashflow).loc[60, "difference"] < -160


@pytest.mark.spec("INC-23")
def test_voluntary_member_pays_on_the_interest_of_the_year_before() -> None:
    """Interest below the allowance counts, too, in full less 51 EUR."""
    plan = WithdrawalPlan(
        monthly_withdrawal=1_450,
        state_pension=StatePension(0.0, start_age=67, adjustment_rate=0.0),
    )
    # The VBL pension lifts the base above the minimum of 1,318.33 EUR.
    result = explain_forecast(
        _profile(),
        [
            _cash(90_000, annual_gain_rate=0.01),
            _asset(
                AssetType.VBL_KLASSIK,
                vbl_monthly_pension=2_000,
                vbl_start_age=60,
            ),
        ],
        plan,
    )
    cashflow = result.cashflow
    assert (cashflow["interest_tax"] == 0).all()
    years = cashflow.iloc[1:].groupby("age_years")
    paid, interest = years["social_insurance"].sum(), years["growth"].sum()
    assert 800 < interest[60] < 1_000
    on_pension = 12 * 2_000 * (0.175 + 0.036)
    assert paid[60] == pytest.approx(on_pension)
    assert paid[61] == pytest.approx(
        on_pension + (interest[60] - 51) * (0.169 + 0.036)
    )
    assert paid[62] == pytest.approx(
        on_pension + (interest[61] - 51) * (0.169 + 0.036)
    )
