"""Tests for what explains a forecast: living costs and the yearly check."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pandas as pd
import pytest
from test_uncertainty import _random_case

from finev import forecast as engine
from finev.cashflow import (
    NEEDS,
    RECONCILIATION_SIGNS,
    SOURCES,
    monthly_reconciliation,
    yearly_funding,
    yearly_reconciliation,
)
from finev.config import get_config
from finev.forecast import (
    ExplainedForecast,
    explain_forecast,
    forecast_wealth,
)
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    FilingStatus,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.uncertainty import without_scenario

#: For the months that are worked out by hand, without tax and insurance.
_no_charges = pytest.mark.usefixtures("no_charges")


def _profile(**overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": 60,
        "retirement_age": 60,
        "end_age": 75,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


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


def _purchase(price: float, age: int, **fields: Any) -> Asset:
    return _asset(
        AssetType.INVESTMENT,
        investment_amount=price,
        investment_age=age,
        **fields,
    )


def _loan(price: float, age: int, payment: float) -> Asset:
    return _purchase(
        price,
        age,
        name="Loan",
        investment_kind=InvestmentKind.LONG_TERM,
        investment_interest_rate=0.04,
        investment_monthly_payment=payment,
    )


def _estate(amount: float, age: int) -> Asset:
    return _asset(
        AssetType.INHERITANCE,
        name=f"Estate {age}",
        inheritance_gross_amount=amount,
        inheritance_age=age,
    )


def _bav(value: float, strategy: BAVStrategy, age: int) -> Asset:
    return _asset(
        AssetType.BAV,
        value,
        annual_gain_rate=0.03,
        bav_strategy=strategy,
        bav_retirement_age=age,
    )


def _depot(value: float, **fields: Any) -> Asset:
    return _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        value,
        **(
            {
                "annual_gain_rate": 0.05,
                "monthly_contribution": 150.0,
                "avd_contribute_after_retirement": True,
                "avd_payout_option": DepotPayoutOption.LUMP_SUM,
            }
            | fields
        ),
    )


def _plan(monthly: float, pension: float = 0.0) -> WithdrawalPlan:
    return WithdrawalPlan(
        monthly_withdrawal=monthly,
        state_pension=StatePension(
            current_monthly_amount=pension, start_age=67
        ),
    )


type Case = tuple[UserProfile, list[Asset], WithdrawalPlan]

#: Growth, inflation, interest and tax are all on, so no error can hide.
_LIVELY: dict[str, float] = {
    "average_inflation_rate": 0.02,
    "debt_interest_rate": 0.08,
}
_WORKER: dict[str, Any] = {
    "current_age_years": 57,
    "current_age_months": 5,
    "retirement_age": 62,
    **_LIVELY,
}
_ETF = _etf(200_000, annual_gain_rate=0.06, initial_cost_basis=60_000)
_CASH = _cash(30_000, annual_gain_rate=0.005, monthly_contribution=200)

#: Each case names what it must reach: a booked component or a column that
#: has to be positive in some month.
_CASES: dict[str, tuple[Case, tuple[str, ...]]] = {
    "every asset type": (
        (
            _profile(**_WORKER),
            [
                _ETF,
                # Enough to outlast the purchase and the loan payments.
                _cash(90_000, annual_gain_rate=0.005),
                _bav(50_000, BAVStrategy.MONTHLY, 63),
                _depot(20_000),
                _estate(500_000, 65),
                _purchase(30_000, 61, name="Car"),
                _loan(50_000, 60, 700),
                _asset(
                    AssetType.VBL_KLASSIK,
                    vbl_monthly_pension=300,
                    vbl_start_age=66,
                ),
                _asset(
                    AssetType.PART_TIME_INCOME,
                    job_gross_monthly_income=500,
                    job_start_age=60,
                    job_end_age=64,
                ),
            ],
            _plan(2_500, pension=900),
        ),
        (
            "state_pension",
            "vbl_pension",
            "bav_payout",
            "part_time_income",
            "depot_payout",
            "one_time_credited",
            "one_time_tax",
            "from_etf",
            "from_cash",
            "contributions",
            "depot_subsidy",
            "growth",
            "purchases",
            "loan_interest",
            "income_received",
            "income_tax",
            "social_insurance",
        ),
    ),
    "debt up to the insolvency cap and out of it": (
        (
            _profile(**_LIVELY),
            [_cash(20_000), _estate(390_000, 72)],
            _plan(2_500),
        ),
        ("borrowed", "debt_interest", "debt_written_off", "one_time_credited"),
    ),
    "debt that a purchase causes and savings repay": (
        (
            _profile(**_WORKER),
            [_cash(1_000, monthly_contribution=900), _purchase(30_000, 59)],
            _plan(100),
        ),
        ("purchases", "debt_interest"),
    ),
    "buffer without an amount": (
        (_profile(**_LIVELY), [_ETF, _buffer(20_000, 0)], _plan(800)),
        ("from_cash", "from_etf"),
    ),
    "buffer spent above its amount, then refilled": (
        (
            _profile(**_LIVELY),
            [
                _ETF,
                _buffer(
                    25_000,
                    15_000,
                    monthly_contribution=100,
                    notgroschen_keep_inflation=True,
                    notgroschen_inflation_rate=0.03,
                ),
            ],
            _plan(1_200),
        ),
        ("from_cash", "from_etf"),
    ),
    "refill that no ETF can pay": (
        (
            _profile(**_LIVELY),
            [
                _etf(3_000, annual_gain_rate=0.06),
                _buffer(5_000, 15_000, monthly_contribution=300),
            ],
            _plan(1_000),
        ),
        ("borrowed",),
    ),
    "depot contributions in retirement and one-time payment": (
        (
            _profile(**_LIVELY),
            [_ETF, _depot(40_000)],
            _plan(1_500),
        ),
        ("depot_payout", "depot_subsidy", "one_time_credited", "one_time_tax"),
    ),
    "bAV all at once": (
        (
            _profile(**_WORKER),
            [_ETF, _CASH, _bav(80_000, BAVStrategy.LUMP_SUM, 64)],
            _plan(1_500),
        ),
        ("taxes", "payout_received", "one_time_credited", "one_time_tax"),
    ),
    "surplus invested": (
        (_profile(**_LIVELY), [_ETF], _plan(500, pension=1_500)),
        ("surplus_invested", "income_received"),
    ),
    "surplus without a target": (
        (
            _profile(**_LIVELY),
            [_bav(50_000, BAVStrategy.MONTHLY, 60)],
            _plan(500, pension=1_500),
        ),
        ("uninvested_income", "social_insurance"),
    ),
    "bAV all at once without a target": (
        (
            _profile(**_LIVELY),
            [_bav(90_000, BAVStrategy.LUMP_SUM, 63)],
            _plan(500),
        ),
        (
            "bav_payout",
            "borrowed",
            "one_time_credited",
            "one_time_uninvested",
            "uninvested_income",
        ),
    ),
    "inheritance without a target": (
        (_profile(**_LIVELY), [_estate(90_000, 63)], _plan(500)),
        ("inheritance", "borrowed", "one_time_credited", "uninvested_income"),
    ),
    "bAV payouts before retirement without a target": (
        (
            _profile(**_WORKER),
            [
                _bav(50_000, BAVStrategy.MONTHLY, 58),
                replace(_bav(40_000, BAVStrategy.LUMP_SUM, 59), name="Two"),
                _purchase(20_000, 58),
            ],
            _plan(0, pension=500),
        ),
        ("uninvested_income", "one_time_tax", "debt_interest"),
    ),
    "taxed inheritance before retirement": (
        (_profile(**_WORKER), [_CASH, _estate(700_000, 59)], _plan(1_000)),
        ("tax_on_inheritance", "income_received"),
    ),
}


def _assert_explained(result: ExplainedForecast) -> None:
    """Check both invariants in every month."""
    cashflow = result.cashflow
    scale = max(result.wealth["total"].abs().max(), 1.0)
    difference = monthly_reconciliation(cashflow)["difference"]
    assert difference.abs().max() < 1e-10 * scale
    lost_income = monthly_reconciliation(cashflow)["lost_income"]
    assert lost_income.abs().max() < 1e-10 * scale
    paid = cashflow[list(SOURCES)].sum(axis="columns")
    need = cashflow[list(NEEDS)].sum(axis="columns")
    assert paid.tolist() == pytest.approx(need.tolist(), abs=1e-6)
    assert (cashflow[list(SOURCES)] >= -1e-6).all(axis=None)
    # Before retirement nothing is withdrawn.
    assert (cashflow["target"][~cashflow["retired"]] == 0).all()


@pytest.mark.parametrize("name", _CASES)
@pytest.mark.spec("FLOW-01", "FLOW-08")
def test_every_month_is_explained(name: str) -> None:
    case, reached = _CASES[name]
    result = explain_forecast(*case)

    _assert_explained(result)
    # The case really covers what its name says.
    for column in reached:
        assert result.cashflow[column].max() > 1, column


@pytest.mark.spec("FLOW-01", "FLOW-08")
def test_random_plans_are_explained() -> None:
    rng = random.Random(11)
    for _ in range(150):
        profile, assets, withdrawal = without_scenario(*_random_case(rng))
        if rng.random() < 0.5:
            assets.append(
                _buffer(
                    rng.uniform(0, 30_000),
                    rng.uniform(1, 30_000),
                    monthly_contribution=rng.uniform(0, 300),
                )
            )
            assets[-1] = replace(assets[-1], name="Amount buffer")
        if rng.random() < 0.5:
            second = _bav(
                rng.uniform(0, 90_000),
                rng.choice(list(BAVStrategy)),
                rng.randint(30, 84),
            )
            assets.append(
                replace(
                    second,
                    name="Second bAV",
                    annual_gain_rate=rng.uniform(-0.1, 0.1),
                    monthly_contribution=rng.uniform(0, 200),
                )
            )
        # Without a depot or a job, a plan runs without any asset to credit.
        if rng.random() < 0.3:
            assets = [
                a
                for a in assets
                if a.asset_type
                not in (
                    AssetType.ETF,
                    AssetType.CASH,
                    AssetType.ALTERSVORSORGEDEPOT,
                    AssetType.PART_TIME_INCOME,
                )
            ]
        profile = replace(
            profile,
            filing_status=rng.choice(list(FilingStatus)),
            partner_income=rng.choice([0, rng.uniform(0, 120_000)]),
            childless=rng.random() < 0.5,
        )
        _assert_explained(explain_forecast(profile, assets, withdrawal))


@pytest.mark.parametrize(
    ("name", "broken"),
    [
        # Money that appears or disappears must show up as a difference.
        ("_apply_growth", lambda state: _add(state, 5.0)),
        ("_repay_debt", lambda state: _add(state, -5.0)),
    ],
)
@_no_charges
@pytest.mark.spec("FLOW-08")
def test_money_that_no_step_books_is_found(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    broken: Callable[[Any], None],
) -> None:
    step = getattr(engine, name)

    def leaking(params: Any, state: Any, *args: Any) -> None:
        step(params, state, *args)
        broken(state)

    monkeypatch.setattr(engine, name, leaking)
    result = explain_forecast(_profile(), [_cash(50_000)], _plan(100))
    monthly = monthly_reconciliation(result.cashflow)
    expected = 5.0 if name == "_apply_growth" else -5.0
    assert monthly["difference"].tolist() == pytest.approx([expected] * 180)
    yearly = yearly_reconciliation(result.cashflow)
    assert yearly.loc[61, "difference"] == pytest.approx(12 * expected)


type _PayOut = Callable[[Any, Any, int], float]


def _lost(pay_out: _PayOut, params: Any, state: Any, age: int) -> float:
    pay_out(params, state, age)
    return 0.0


def _not_taken_out(
    pay_out: _PayOut, params: Any, state: Any, age: int
) -> float:
    before = list(state.balances)
    net = pay_out(params, state, age)
    state.balances = before
    return net


def _tax_not_booked(
    apply_charges: Callable[[Any, int], float], state: Any, age: int
) -> float:
    before = state.taxes
    charges = apply_charges(state, age)
    state.taxes = before
    return charges


@pytest.mark.parametrize("target", [0, 1_000])
@pytest.mark.parametrize("saved", [0, 200_000])
@pytest.mark.parametrize(
    ("bug", "error"),
    [(_lost, -1.0), (_not_taken_out, 1.0), (_tax_not_booked, -0.2)],
)
@pytest.mark.spec("FLOW-08")
def test_a_wrong_bav_payout_is_found(
    monkeypatch: pytest.MonkeyPatch,
    target: float,
    saved: float,
    bug: Callable[..., float],
    error: float,
    flat_tax: Callable[[float], None],
) -> None:
    """Every such bug fails the check, in the month of the payout.

    For a payout at once see ``test_one_time_payments.py``.
    """
    flat_tax(0.2)
    name = "_apply_charges" if bug is _tax_not_booked else "_apply_bav_payout"
    step = getattr(engine, name)
    monkeypatch.setattr(engine, name, lambda *args: bug(step, *args))
    bav = replace(_bav(10_800, BAVStrategy.MONTHLY, 67), annual_gain_rate=0.0)
    assets = [bav, _cash(saved)] if saved else [bav]
    result = explain_forecast(
        _profile(current_age_years=66, retirement_age=66, end_age=68),
        assets,
        _plan(target),
    )
    monthly = monthly_reconciliation(result.cashflow)
    assert monthly.loc[:11, "difference"].abs().max() < 1e-6
    assert monthly.loc[12, "difference"] == pytest.approx(error * 50)


@_no_charges
@pytest.mark.spec("FLOW-08")
def test_income_that_never_arrives_is_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both checks show it: the total and the use of the income."""
    monkeypatch.setattr(engine, "_credit_one_time", lambda *args: None)
    result = explain_forecast(
        _profile(), [_cash(200_000), _estate(50_000, 62)], _plan(1_000)
    )
    monthly = monthly_reconciliation(result.cashflow)
    assert monthly.loc[24, "difference"] == pytest.approx(-50_000)
    assert monthly.loc[24, "lost_income"] == pytest.approx(50_000)
    yearly = yearly_reconciliation(result.cashflow)
    assert yearly.loc[62, "lost_income"] == pytest.approx(50_000)


@pytest.mark.spec("FLOW-08")
def test_surplus_that_is_dropped_is_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(engine, "_credit_one_time", lambda *args: None)
    result = explain_forecast(
        _profile(retirement_age=65),
        [_cash(1_000), _estate(50_000, 61)],
        _plan(0),
    )
    monthly = monthly_reconciliation(result.cashflow)
    assert monthly["lost_income"].sum() > 30_000


@_no_charges
@pytest.mark.spec("WDR-06")
def test_income_is_used_in_its_order() -> None:
    """The target of 1,000 EUR needs only part of the second income."""
    result = explain_forecast(
        _profile(current_age_years=67, retirement_age=67),
        [
            _cash(0),
            _asset(
                AssetType.PART_TIME_INCOME,
                job_gross_monthly_income=500,
                job_start_age=67,
                job_end_age=70,
            ),
        ],
        WithdrawalPlan(
            monthly_withdrawal=1_000,
            state_pension=StatePension(
                current_monthly_amount=800,
                start_age=67,
                adjustment_rate=0.0,
            ),
        ),
    )
    month = result.cashflow.loc[1]
    assert month["state_pension"] == pytest.approx(800)
    assert month["part_time_income"] == pytest.approx(200)
    assert month["surplus_invested"] == pytest.approx(300)


def _add(state: Any, amount: float) -> None:
    state.balances = [state.balances[0] + amount, *state.balances[1:]]


@pytest.mark.parametrize("name", _CASES)
@pytest.mark.spec("FLOW-01")
def test_the_explained_forecast_is_the_forecast(name: str) -> None:
    case, _ = _CASES[name]
    result = explain_forecast(*case)
    pd.testing.assert_frame_equal(
        result.wealth, forecast_wealth(*case), check_exact=True
    )
    pd.testing.assert_series_equal(
        result.cashflow["total"], result.wealth["total"], check_exact=True
    )


@_no_charges
@pytest.mark.spec("FLOW-02")
def test_sources_are_used_in_order() -> None:
    """A month worked out by hand.

    The target is 3,000 EUR. Pension 800, job 700 and depot 200 leave 1,300.
    Cash holds 520 EUR of them, and the ETF, two thirds of it gains, pays the
    other 780. The allowance covers the taxable gains of month 1.
    """
    result = explain_forecast(
        _profile(current_age_years=67, retirement_age=67),
        [
            _etf(60_000, initial_cost_basis=20_000),
            _cash(520),
            _depot(
                215 * 200,
                annual_gain_rate=0.0,
                avd_payout_option=DepotPayoutOption.MONTHLY,
                avd_payout_start_age=67,
                avd_payout_end_age=85,
            ),
            _asset(
                AssetType.PART_TIME_INCOME,
                job_gross_monthly_income=700,
                job_start_age=67,
                job_end_age=70,
            ),
        ],
        WithdrawalPlan(
            monthly_withdrawal=3_000,
            state_pension=StatePension(
                current_monthly_amount=800,
                start_age=67,
                adjustment_rate=0.0,
            ),
        ),
    )
    month = result.cashflow.loc[1]
    used = {name: month[name] for name in SOURCES if month[name]}
    assert used == pytest.approx(
        {
            "state_pension": 800,
            "part_time_income": 700,
            "depot_payout": 200,
            "from_cash": 520,
            "from_etf": 780,
        }
    )
    assert month["sale_tax"] == 0


@_no_charges
@pytest.mark.spec("FLOW-01", "FLOW-02")
def test_the_tax_on_the_sale_is_part_of_the_need() -> None:
    # A single ETF that is all gains, with a target far above the allowance.
    result = explain_forecast(
        _profile(), [_etf(1_000_000, initial_cost_basis=0)], _plan(10_000)
    )
    config = get_config()
    month = result.cashflow.loc[1]
    sold = 1_000_000 - result.wealth.loc[1, "ETF"]
    taxed = sold * config.etf.taxable_share - config.etf.steuerfreibetrag_euro
    assert month["sale_tax"] == pytest.approx(
        taxed * config.capital_gains_tax_rate
    )
    assert month["from_etf"] == pytest.approx(sold)
    assert sold == pytest.approx(10_000 + month["sale_tax"])
    funding = yearly_funding(result.cashflow)
    assert funding["need"].tolist() == pytest.approx(
        (10_000 + funding["sale_tax"]).tolist()
    )
    assert funding.loc[61, "sale_tax"] > 1_000


@_no_charges
@pytest.mark.spec("FLOW-02")
def test_the_tax_on_other_sales_is_not_in_the_need() -> None:
    # The car costs far more taxable gains than the allowance covers.
    result = explain_forecast(
        _profile(),
        [_etf(1_000_000, initial_cost_basis=0), _purchase(50_000, 61)],
        _plan(0),
    )
    year = yearly_reconciliation(result.cashflow).loc[61]
    assert year["taxes_on_sales"] < -5_000
    assert (result.cashflow["sale_tax"] == 0).all()
    assert (yearly_funding(result.cashflow)["need"] == 0).all()


@_no_charges
@pytest.mark.spec("FLOW-02")
def test_other_payments_are_not_living_costs() -> None:
    # The car and the depot contributions are paid from the same account.
    result = explain_forecast(
        _profile(),
        [
            _cash(100_000),
            _purchase(20_000, 61),
            _depot(0, annual_gain_rate=0.0),
        ],
        _plan(1_000),
    )
    assert result.cashflow.loc[1:60, "from_cash"].tolist() == pytest.approx(
        [1_000] * 60
    )
    # They do leave the account: 12 months of 1,000 and 150 EUR and the car.
    assert result.wealth.loc[12, "Cash"] == pytest.approx(66_200)


@_no_charges
@pytest.mark.spec("FLOW-02")
def test_a_buffer_above_its_amount_counts_as_cash() -> None:
    result = explain_forecast(
        _profile(), [_buffer(12_500, 10_000)], _plan(1_000)
    )
    flows = result.cashflow.loc[1:4]
    assert flows["from_cash"].tolist() == pytest.approx([1_000, 1_000, 500, 0])
    assert flows["borrowed"].tolist() == pytest.approx([0, 0, 500, 1_000])


@_no_charges
@pytest.mark.spec("FLOW-08")
def test_a_refill_costs_only_its_tax() -> None:
    result = explain_forecast(
        _profile(),
        [
            _etf(100_000, initial_cost_basis=0),
            _buffer(0, 10_000, monthly_contribution=1_000),
        ],
        _plan(0),
    )
    assert result.wealth.loc[10, "Buffer"] == pytest.approx(10_000)
    monthly = monthly_reconciliation(result.cashflow)
    taxes = result.wealth["taxes"].sum()
    assert taxes > 100
    assert monthly["taxes_on_sales"].sum() == pytest.approx(-taxes)
    others = [
        name for name in RECONCILIATION_SIGNS if name != "taxes_on_sales"
    ]
    assert (monthly[others] == 0).all(axis=None)


@_no_charges
@pytest.mark.spec("FLOW-03")
def test_a_year_averages_its_months_in_retirement() -> None:
    # Start at 60 years 9 months. The prices rise by 12% a year.
    profile = _profile(
        current_age_months=9, end_age=62, average_inflation_rate=0.12
    )
    cashflow = explain_forecast(
        profile, [_cash(100_000)], _plan(1_000)
    ).cashflow

    nominal = yearly_funding(cashflow)
    # Month 0 (60 years 9 months) pays nothing, so 60 has two months.
    assert nominal["months"].to_dict() == {60: 2, 61: 12, 62: 1}
    level = 1.12 ** (1 / 12)
    assert nominal["target"].tolist() == pytest.approx(
        [
            1_000 * (level + level**2) / 2,
            1_000 * sum(level**month for month in range(3, 15)) / 12,
            1_000 * level**15,
        ]
    )
    assert nominal["from_cash"].tolist() == pytest.approx(
        nominal["target"].tolist()
    )
    real = yearly_funding(cashflow, todays_money=True)
    assert real["target"].tolist() == pytest.approx([1_000] * 3)
    assert real["from_cash"].tolist() == pytest.approx([1_000] * 3)


@pytest.mark.spec("FLOW-03")
def test_years_before_retirement_have_no_living_costs() -> None:
    cashflow = explain_forecast(
        _profile(current_age_years=58), [_cash(100_000)], _plan(1_000)
    ).cashflow
    assert yearly_funding(cashflow).index.tolist() == list(range(60, 76))
    assert yearly_reconciliation(cashflow).index.tolist() == list(
        range(58, 76)
    )


@_no_charges
@pytest.mark.spec("FLOW-08", "FLOW-09")
def test_a_year_adds_up_by_hand() -> None:
    """Age 61: contributions, a car and a financed kitchen."""
    result = explain_forecast(
        _profile(current_age_years=60, retirement_age=62, end_age=64),
        [
            _cash(50_000, monthly_contribution=100),
            _purchase(20_000, 61, name="Car"),
            _purchase(
                12_000,
                61,
                name="Kitchen",
                investment_kind=InvestmentKind.LONG_TERM,
                investment_interest_rate=0.0,
                investment_monthly_payment=1_000,
            ),
        ],
        _plan(500),
    )
    yearly = yearly_reconciliation(result.cashflow)

    working = yearly.loc[61]
    assert working["opening"] == pytest.approx(51_100)
    assert working["contributions"] == pytest.approx(1_200)
    assert working["purchases"] == pytest.approx(-32_000)
    assert working["closing"] == pytest.approx(20_300)
    # Paying the loan off changes no wealth.
    retired = yearly.loc[62]
    assert retired["target"] == pytest.approx(-6_000)
    assert retired["closing"] == pytest.approx(14_300)
    assert yearly["difference"].abs().max() < 1e-8


@_no_charges
@pytest.mark.spec("FLOW-08")
def test_written_off_debt_is_a_component() -> None:
    result = explain_forecast(
        _profile(debt_interest_rate=0.08), [_cash(0)], _plan(5_000)
    )
    floor = get_config().insolvency.schwelle_euro
    yearly = yearly_reconciliation(result.cashflow)
    last_full = yearly.loc[74]
    assert last_full["opening"] == last_full["closing"] == -floor
    interest = 12 * (floor + 5_000) * (1.08 ** (1 / 12) - 1)
    assert last_full["debt_interest"] == pytest.approx(-interest)
    assert last_full["debt_written_off"] == pytest.approx(60_000 + interest)
