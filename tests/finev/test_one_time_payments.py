"""One-time payments: where the money goes, and the tax that they bear.

The expected taxes come from the tariff of 2026 as written in the sources
(``_tariff`` of ``test_forecast_taxes``), not from the calculators.
"""

from __future__ import annotations

import random
from dataclasses import fields, replace
from typing import Any

import pandas as pd
import pytest
from test_forecast_taxes import (
    _asset,
    _bav,
    _cash,
    _joint,
    _plan,
    _profile,
    _tariff,
)
from test_uncertainty import _random_case

from finev import forecast as engine
from finev.cashflow import (
    OneTimePayment,
    monthly_reconciliation,
    yearly_funding,
    yearly_reconciliation,
)
from finev.config import get_config
from finev.forecast import (
    ExplainedForecast,
    borrows_for_living_costs,
    explain_forecast,
    forecast_wealth,
)
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    FilingStatus,
    InheritanceRelationship,
)
from finev.tax_year import MonthIncome, Person, year_charges
from finev.uncertainty import without_scenario

_no_charges = pytest.mark.usefixtures("no_charges")
_USES = ("repaid", "to_etf", "to_cash", "living_costs", "uninvested")
#: Employee and pensioner contributions on a state pension of 1,500 EUR.
_ON_PENSION = 18_000 * (0.0875 + 0.036)
#: Taxable part of that pension in 2026 less 102 and 36 EUR.
_PENSION = 18_000 * 0.84 - 102 - 36 - _ON_PENSION
#: Relief of § 24a EStG for the year after the 64th birthday, 2024.
_RELIEF = 646


def _etf(value: float = 0.0, **fields: Any) -> Asset:
    return _asset(AssetType.ETF, value, **fields)


def _estate(amount: float = 40_000, age: int = 67, **fields: Any) -> Asset:
    return _asset(
        AssetType.INHERITANCE,
        inheritance_gross_amount=amount,
        inheritance_age=age,
        **({"name": "Estate"} | fields),
    )


def _at_once(value: float = 40_000, age: int = 67) -> Asset:
    return _bav(value, BAVStrategy.LUMP_SUM, age, 85)


def _depot(value: float, age: int = 67) -> Asset:
    """Return a depot that pays 30% at once and the rest over 20 years."""
    return _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        value,
        avd_payout_option=DepotPayoutOption.LUMP_SUM,
        avd_lump_sum_ratio=0.3,
        avd_payout_start_age=age,
        avd_payout_end_age=age + 20,
    )


def _uses(result: ExplainedForecast) -> list[dict[str, float]]:
    """Return what each payment was used for, without the zeros."""
    return [
        {use: row[use] for use in _USES if row[use]}
        for _, row in result.payments.iterrows()
    ]


def _assert_checks_pass(result: ExplainedForecast) -> None:
    monthly = monthly_reconciliation(result.cashflow)
    scale = max(result.wealth["total"].abs().max(), 1.0)
    for check in ("difference", "lost_income"):
        assert monthly[check].abs().max() < 1e-10 * scale
    payments = result.payments
    net = payments["gross"] - payments["tax"]
    assert payments[list(_USES)].sum(axis="columns").tolist() == pytest.approx(
        net.tolist()
    )
    assert (payments[list(_USES)] >= 0).all(axis=None)


# ── Where the money goes ─────────────────

_PAYERS = {
    "inheritance": _estate(),
    "bAV at once": _at_once(),
    "monthly bAV after its end age": _bav(40_000, BAVStrategy.MONTHLY, 60, 62),
}
_TARGETS: dict[str, tuple[list[Asset], str]] = {
    "ETF": ([_etf(10_000)], "to_etf"),
    "Cash": ([_cash(10_000)], "to_cash"),
    "both": ([_cash(10_000), _etf(10_000)], "to_etf"),
}


@pytest.mark.parametrize("payer", _PAYERS)
@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("retirement_age", [67, 69])
@_no_charges
@pytest.mark.spec("WDR-10", "INH-01", "BAV-04", "FLOW-12")
def test_a_payment_goes_to_the_assets_and_not_to_the_need(
    payer: str, target: str, retirement_age: int
) -> None:
    """A pension of 1,500 EUR leaves 500 EUR of the need open."""
    assets, use = _TARGETS[target]
    result = explain_forecast(
        _profile(retirement_age=retirement_age),
        [*assets, _PAYERS[payer]],
        _plan(2_000, 1_500),
    )
    _assert_checks_pass(result)
    assert _uses(result) == [pytest.approx({use: 40_000})]
    assert result.payments.loc[0, ["age_years", "age_months"]].tolist() == [
        67,
        0,
    ]
    month = result.cashflow.loc[1]
    assert month["bav_payout"] == month["inheritance"] == 0
    assert month["surplus_invested"] == (0 if retirement_age == 67 else 1_500)
    held = 10_000 * len(assets) + 40_000
    drawn = -500 if retirement_age == 67 else 1_500
    names = [asset.name for asset in assets]
    assert result.wealth.loc[1, names].sum() == pytest.approx(held + drawn)
    if retirement_age == 67:
        assert month["from_etf"] + month["from_cash"] == pytest.approx(500)
        assert month["borrowed"] == 0


@_no_charges
@pytest.mark.spec("WDR-10", "AVD-01", "AVD-09")
def test_the_instalment_of_a_depot_still_pays_the_need() -> None:
    result = explain_forecast(
        _profile(), [_etf(), _depot(100_000)], _plan(2_000, 1_500)
    )
    _assert_checks_pass(result)
    assert _uses(result) == [pytest.approx({"to_etf": 30_000})]
    month = result.cashflow.loc[1]
    # 70,000 EUR over 240 months.
    assert month["depot_payout"] == pytest.approx(70_000 / 240)
    assert month["from_etf"] == pytest.approx(500 - 70_000 / 240)


@_no_charges
@pytest.mark.spec("WDR-10", "WDR-06")
def test_etf_assets_share_a_payment_by_their_balance() -> None:
    result = explain_forecast(
        _profile(),
        [_etf(30_000, name="A"), _etf(10_000, name="B"), _estate()],
        _plan(0),
    )
    assert result.wealth.loc[1, ["A", "B"]].tolist() == pytest.approx(
        [60_000, 20_000]
    )


@pytest.mark.parametrize(
    ("assets", "expected"),
    [
        ([_cash()], {"repaid": 12_000, "to_cash": 28_000}),
        ([_etf()], {"repaid": 12_000, "to_etf": 28_000}),
        ([], {"repaid": 12_000, "living_costs": 1_000, "uninvested": 27_000}),
    ],
)
@pytest.mark.parametrize("payer", [_estate(age=68), _at_once(age=68)])
@_no_charges
@pytest.mark.spec("WDR-10", "WDR-11", "WDR-07")
def test_a_payment_repays_debt_first(
    assets: list[Asset], expected: dict[str, float], payer: Asset
) -> None:
    """Twelve months borrow 1,000 EUR each before the money arrives."""
    result = explain_forecast(_profile(), [*assets, payer], _plan(1_000))
    _assert_checks_pass(result)
    assert _uses(result) == [pytest.approx(expected)]
    month = result.cashflow.loc[13]
    assert month["borrowed"] == 0
    assert month["uninvested_income"] == pytest.approx(
        expected.get("uninvested", 0)
    )
    assert month["one_time_uninvested"] == month["uninvested_income"]


@_no_charges
@pytest.mark.spec("WDR-11")
def test_debt_takes_all_of_a_small_payment() -> None:
    result = explain_forecast(_profile(), [_estate(10_000, 68)], _plan(1_000))
    assert _uses(result) == [pytest.approx({"repaid": 10_000})]
    assert result.cashflow.loc[13, "borrowed"] == pytest.approx(1_000)
    assert "uninvested_income" not in result.wealth


@pytest.mark.parametrize(
    ("payer", "source"),
    [(_estate(), "inheritance"), (_at_once(), "bav_payout")],
)
@pytest.mark.parametrize("buffer", [False, True])
@_no_charges
@pytest.mark.spec("WDR-11", "WDR-07", "FLOW-02")
def test_without_a_home_a_payment_pays_the_open_need(
    payer: Asset, source: str, buffer: bool
) -> None:
    """A Notgroschen receives nothing and is not needed for the 500 EUR."""
    reserve = _cash(5_000, notgroschen=True, notgroschen_target=1_000)
    result = explain_forecast(
        _profile(),
        [payer, *([reserve] if buffer else [])],
        _plan(2_000, 1_500),
    )
    _assert_checks_pass(result)
    assert _uses(result) == [
        pytest.approx({"living_costs": 500, "uninvested": 39_500})
    ]
    month = result.cashflow.loc[1]
    assert month["state_pension"] == pytest.approx(1_500)
    assert month[source] == pytest.approx(500)
    assert month["from_cash"] == month["borrowed"] == 0
    assert result.wealth.loc[1, "uninvested_income"] == pytest.approx(39_500)
    assert result.wealth.loc[1, "total"] == (5_000 if buffer else 0)
    # The monthly numbers of the year do not mix with the payment.
    funding = yearly_funding(result.cashflow).loc[67]
    assert funding["uninvested_income"] == 0
    assert funding[source] == pytest.approx(500 / 12)


@_no_charges
@pytest.mark.spec("WDR-10", "FLOW-11")
def test_payments_of_one_month_arrive_in_order() -> None:
    """Debt of 12,000 EUR: only the first payments repay it."""
    result = explain_forecast(
        _profile(),
        [
            _depot(100_000, 68),
            _at_once(5_000, 68),
            _estate(4_000, 68),
            _estate(6_000, 68, name="Second estate"),
            _cash(),
        ],
        _plan(1_000),
    )
    _assert_checks_pass(result)
    assert result.payments["source"].tolist() == [
        "inheritance",
        "inheritance",
        "bav_payout",
        "depot_payout",
    ]
    assert _uses(result) == [
        pytest.approx({"repaid": 4_000}),
        pytest.approx({"repaid": 6_000}),
        pytest.approx({"repaid": 2_000, "to_cash": 3_000}),
        pytest.approx({"to_cash": 30_000}),
    ]


@pytest.mark.spec("INH-01", "FLOW-12")
def test_an_inheritance_bears_only_its_own_tax() -> None:
    """120,000 EUR, class III: 30% of 100,000 EUR."""
    estate = _estate(
        120_000, inheritance_relationship=InheritanceRelationship.KLASSE_III
    )
    plan = _plan(1_000, 1_500)
    result = explain_forecast(_profile(), [_cash(), estate], plan)
    without = explain_forecast(_profile(), [_cash()], plan)
    _assert_checks_pass(result)
    assert result.payments.loc[0, "tax"] == pytest.approx(30_000)
    assert _uses(result) == [pytest.approx({"to_cash": 90_000})]
    assert result.wealth.loc[1, "net_cashflow"] == pytest.approx(
        90_000 + 1_500 - 1_000
    )
    assert (result.cashflow["one_time_tax"] == 0).all()
    pd.testing.assert_series_equal(
        result.cashflow["income_tax"], without.cashflow["income_tax"]
    )


# ── The tax that a payout bears ──────────


def _on_bav(amount: float) -> float:
    """Return the monthly contributions of a pensioner on a bAV at once."""
    share = amount / 120
    return 0.175 * (share - 197.75) + 0.036 * share


@pytest.mark.parametrize("partner", [None, 30_000])
@pytest.mark.spec("INC-18", "INC-21", "BAV-07", "WDR-10", "FLOW-12")
def test_a_bav_at_once_bears_its_additional_tax(partner: float | None) -> None:
    result = explain_forecast(
        _profile(
            filing_status=(
                FilingStatus.SINGLE
                if partner is None
                else FilingStatus.MARRIED
            ),
            partner_income=partner or 0,
        ),
        [_etf(), _at_once()],
        _plan(1_000, 1_500),
    )
    _assert_checks_pass(result)
    # The month of the payout and 11 of the 120 months with contributions.
    regular = _PENSION - 11 * _on_bav(40_000)
    if partner is None:
        monthly = _tariff(regular)
        additional = _tariff(regular + 40_000 - _RELIEF) - monthly
    else:
        monthly = _joint(partner + regular) - _joint(partner)
        additional = _joint(partner + regular + 40_000 - _RELIEF) - _joint(
            partner + regular
        )
    payment = result.payments.loc[0]
    assert payment["tax"] == pytest.approx(additional)
    assert payment["to_etf"] == pytest.approx(40_000 - additional)
    first = result.cashflow[result.cashflow["age_years"] == 67]
    assert first["income_tax"].tolist() == pytest.approx([monthly / 12] * 12)
    assert first["one_time_tax"].tolist() == pytest.approx(
        [additional] + [0] * 11
    )
    # The rate of the year is that of the pension.
    funding = yearly_funding(result.cashflow).loc[67]
    assert funding["tax_rate"] == pytest.approx(monthly / 18_000)
    assert funding["gross_income"] == pytest.approx(1_500)
    # The yearly check names the tax on its own.
    yearly = yearly_reconciliation(result.cashflow).loc[67]
    assert yearly["one_time_tax"] == pytest.approx(-additional)
    assert result.wealth.loc[1, "taxes"] == pytest.approx(
        monthly / 12 + additional + result.cashflow.loc[1, "sale_tax"]
    )


@pytest.mark.spec("INC-18", "INC-20", "BAV-08", "WDR-10")
def test_a_payout_next_to_a_salary_bears_its_additional_tax() -> None:
    result = explain_forecast(
        _profile(age=62, retirement_age=65, end_age=66),
        [_cash(), _at_once(age=62)],
        _plan(0, annual_income=30_000, salary_growth_rate=0.0),
    )
    _assert_checks_pass(result)
    paid = 30_000 * (0.093 + 0.0875 * 0.96 + 0.018)
    salary = 30_000 - 1_230 - 36 - paid
    insurance = 11 * _on_bav(40_000)
    additional = _tariff(salary + 40_000 - 102 - insurance) - _tariff(
        salary - insurance
    )
    assert result.payments.loc[0, "tax"] == pytest.approx(additional)
    year = result.cashflow[result.cashflow["age_years"] == 62].sum()
    # The contributions save tax on the salary, as in every later year.
    assert year["income_tax"] == pytest.approx(
        _tariff(salary - insurance) - _tariff(salary)
    )


@pytest.mark.spec("INC-18", "AVD-09")
def test_a_depot_bears_the_tax_of_its_one_time_payment() -> None:
    result = explain_forecast(
        _profile(), [_etf(), _depot(100_000)], _plan(0, 1_500)
    )
    _assert_checks_pass(result)
    # The instalments of the year: 12 of 240, on 70,000 EUR.
    regular = _PENSION + 3_500 - 0.136 * 3_500
    additional = _tariff(_PENSION + 33_500 - _RELIEF) - _tariff(regular)
    assert result.payments.loc[0, "tax"] == pytest.approx(additional)
    year = result.cashflow[result.cashflow["age_years"] == 67].sum()
    assert year["income_tax"] == pytest.approx(_tariff(regular))
    # The compulsory insurance of pensioners does not count the depot.
    assert year["social_insurance"] == pytest.approx(_ON_PENSION)


@pytest.mark.spec("INC-18")
def test_two_payouts_share_their_tax_by_the_taxable_part() -> None:
    """24,000 EUR of a bAV and 18,000 EUR of a depot in one month."""
    result = explain_forecast(
        _profile(), [_etf(), _depot(60_000), _at_once(24_000)], _plan(0, 1_500)
    )
    _assert_checks_pass(result)
    paid = 11 * _on_bav(24_000)
    # The instalments of the year: 12 of 240, on 42,000 EUR.
    regular = _tariff(_PENSION + 2_100 - 0.136 * 2_100 - paid)
    additional = _tariff(_PENSION + 44_100 - _RELIEF - paid) - regular
    taxes = result.payments.set_index("source")["tax"]
    assert taxes["bav_payout"] == pytest.approx(additional * 4 / 7)
    assert taxes["depot_payout"] == pytest.approx(additional * 3 / 7)


@pytest.mark.spec("INC-18")
def test_payouts_in_different_months_pay_in_their_own_month() -> None:
    """A taxed part of 10,000 and 30,000 EUR in the months 3 and 8.

    A forecast has payouts at once only in the first month of a tax year, so
    this asks the function itself.
    """
    person = Person(config=get_config())
    months = tuple(MonthIncome(state_pension=2_000) for _ in range(12))
    plans = [engine._MonthPlan() for _ in months]
    small = engine._OneTimePayout(0, "depot_payout", 20_000, 10_000)
    large = engine._OneTimePayout(1, "bav_payout", 30_000, 30_000)
    plans[3].one_time_payouts.append(small)
    plans[8].one_time_payouts.append(large)
    regular = year_charges(months, person)
    charges = engine._tax_one_time_payouts(plans, months, person, regular)

    paid = 12 * 2_000 * 0.1235
    taxable = 24_000 - 102 - 36 - paid
    additional = _tariff(taxable + 40_000) - _tariff(taxable)
    assert small.tax == pytest.approx(additional / 4)
    assert large.tax == pytest.approx(additional * 3 / 4)
    assert sum(regular.tax) + small.tax + large.tax == pytest.approx(
        sum(charges.tax)
    )
    assert charges.insurance == regular.insurance


@pytest.mark.spec("INC-18", "FLOW-12")
def test_the_regular_tax_is_the_same_with_and_without_a_payout() -> None:
    """20,000 EUR are 167 EUR a month, below the limit for contributions."""
    plan = _plan(1_000, 2_500)
    result = explain_forecast(_profile(), [_cash(), _at_once(20_000)], plan)
    without = explain_forecast(_profile(), [_cash()], plan)
    assert result.payments.loc[0, "tax"] > 1_000
    for column in ("income_tax", "social_insurance", "gross_income"):
        pd.testing.assert_series_equal(
            result.cashflow[column], without.cashflow[column], check_exact=True
        )
    with_payout = yearly_funding(result.cashflow)
    unpaid = yearly_funding(without.cashflow)
    pd.testing.assert_series_equal(with_payout["need"], unpaid["need"])
    pd.testing.assert_series_equal(with_payout["tax_rate"], unpaid["tax_rate"])


@pytest.mark.spec("INC-18", "BAV-09")
def test_a_payout_in_a_short_first_year() -> None:
    """Five months are left of the year of age 67."""
    result = explain_forecast(
        _profile(current_age_years=67, current_age_months=6),
        [_cash(), _at_once(age=65)],
        _plan(0, 1_500),
    )
    _assert_checks_pass(result)
    assert result.payments.loc[0, "age_months"] == 7
    on_pension = 5 * 1_500 * 0.1235
    first = result.cashflow[result.cashflow["age_years"] == 67].sum()
    paid = on_pension + 4 * _on_bav(40_000)
    assert first["social_insurance"] == pytest.approx(paid)
    # The pension of these months is below the basic allowance.
    assert first["income_tax"] == 0
    # The pension began in 2025: 16.5% are free of tax.
    taxable = 5 * 1_500 * 0.835 + 40_000 - 102 - 36 - paid
    # The 64th birthday was in 2022, so the relief is that of 2023.
    assert result.payments.loc[0, "tax"] == pytest.approx(
        _tariff(taxable - 665)
    )


# ── The checks and the other runs ────────


@pytest.mark.parametrize(
    ("bug", "difference", "lost"),
    [("lost", -1.0, 1.0), ("not taken out", 1.0, 0.0), ("tax", -0.2, 0.2)],
)
@pytest.mark.parametrize("home", [False, True])
@pytest.mark.parametrize("target", [0, 1_000])
@pytest.mark.parametrize("retirement_age", [66, 68])
@pytest.mark.spec("FLOW-08")
def test_a_wrong_payout_at_once_is_found(
    monkeypatch: pytest.MonkeyPatch,
    flat_tax: Any,
    bug: str,
    difference: float,
    lost: float,
    home: bool,
    target: float,
    retirement_age: int,
) -> None:
    """In euros of a payout of 10,000 EUR with a tax of 20%."""
    flat_tax(0.2)
    credit, take = engine._credit_one_time, engine._take_payout

    def broken_take(state: Any, index: int, gross: float) -> None:
        take(state, index, gross)
        state.balances[index] += gross

    def unbooked(params: Any, state: Any, *args: Any) -> None:
        credit(params, state, *args)
        state.taxes -= args[-1].tax
        state.flows.one_time_tax -= args[-1].tax

    if bug == "lost":
        # The tax is paid from it, but the rest never arrives.
        monkeypatch.setattr(
            engine,
            "_credit_one_time",
            lambda params, state, age, payment: unbooked_loss(state, payment),
        )

        def unbooked_loss(state: Any, payment: OneTimePayment) -> None:
            state.flows.one_time_tax -= payment.tax

    elif bug == "tax":
        monkeypatch.setattr(engine, "_credit_one_time", unbooked)
    else:
        monkeypatch.setattr(engine, "_take_payout", broken_take)
    result = explain_forecast(
        _profile(age=66, retirement_age=retirement_age, end_age=69),
        [_at_once(10_000), *([_cash(50_000)] if home else [])],
        _plan(target),
    )
    monthly = monthly_reconciliation(result.cashflow)
    assert monthly.loc[:12, "difference"].abs().max() < 1e-6
    month = monthly.loc[13]
    assert month["difference"] == pytest.approx(difference * 10_000)
    assert month["lost_income"] == pytest.approx(lost * 10_000, abs=1e-6)


@pytest.mark.spec("FLOW-08", "FLOW-12")
def test_payments_of_random_plans_are_explained() -> None:
    rng = random.Random(41)
    seen: set[str] = set()
    for _ in range(80):
        profile, assets, plan = without_scenario(*_random_case(rng))
        assets.append(
            _estate(
                rng.uniform(1_000, 900_000),
                rng.randint(40, 80),
                name="Second estate",
            )
        )
        assets.append(
            replace(
                _at_once(rng.uniform(100, 300_000), rng.randint(40, 80)),
                name="Second bAV",
            )
        )
        kind = rng.random()
        if kind < 0.3:
            assets = [
                a
                for a in assets
                if a.asset_type in (AssetType.BAV, AssetType.INHERITANCE)
            ]
        elif kind < 0.6:
            assets = [a for a in assets if a.asset_type != AssetType.ETF]
            assets.append(_cash(name="Account"))
        result = explain_forecast(profile, assets, plan)
        _assert_checks_pass(result)
        # The records change nothing.
        pd.testing.assert_frame_equal(
            result.wealth,
            forecast_wealth(profile, assets, plan),
            check_exact=True,
        )
        seen |= {
            use for use in _USES if (result.payments[use] > 1).any()
        } | set(result.payments["source"])
    assert seen == {*_USES, "inheritance", "bav_payout", "depot_payout"}


@pytest.mark.spec("FLOW-11")
def test_a_plan_without_a_payment_has_an_empty_frame() -> None:
    result = explain_forecast(_profile(), [_cash(1_000)], _plan(0))
    assert result.payments.empty
    assert result.payments.columns.tolist() == [
        "age_years",
        "age_months",
        *(one.name for one in fields(OneTimePayment)),
    ]


@_no_charges
@pytest.mark.spec("WDR-10", "WDR-11", "RET-01")
def test_the_retirement_search_sees_the_same_rule() -> None:
    """37 months from 67 on cost 37,000 EUR."""

    def borrows(assets: list[Asset]) -> bool:
        return borrows_for_living_costs(_profile(), assets, _plan(1_000))

    assert not borrows([_cash(), _estate(37_000)])
    assert borrows([_cash(), _estate(36_000)])
    # Without a home the payment only pays for its own month.
    assert borrows([_estate(37_000)])


@pytest.mark.spec("INC-05", "INC-18")
def test_a_payout_at_once_raises_the_depot_refund_of_its_year() -> None:
    """The refund uses the whole income: here it lies in the 42% zone.

    The taxable income is about 74,000 EUR with the payout and 23,000 EUR
    without it. The refund would then only be about a quarter of the
    contributions and allowances.
    """
    depot = _asset(AssetType.ALTERSVORSORGEDEPOT, monthly_contribution=150)
    wealth = forecast_wealth(
        _profile(age=60, retirement_age=62),
        [_etf(), depot, _at_once(51_500, 60)],
        _plan(0, annual_income=30_000, salary_growth_rate=0.0),
    )
    assert wealth.loc[12, "depot_subsidy"] == pytest.approx(0.42 * 2_340)
