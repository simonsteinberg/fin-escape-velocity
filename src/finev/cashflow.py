"""What explains a forecast: the money that moves in each month and year.

The engine (:mod:`finev.forecast`) books every movement into a
:class:`MonthFlows` where it happens. This module only adds the months up. The
rules are in ``docs/specs/cashflow.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

#: Column with the surplus income that no ETF or regular Cash asset could
#: receive (``docs/specs/withdrawals.md``).
UNINVESTED_INCOME_COLUMN = "uninvested_income"


#: Column with the contributions to social insurance of the month
#: (``docs/specs/income-tax.md``).
SOCIAL_INSURANCE_COLUMN = "social_insurance"


@dataclass(slots=True)
class OneTimePayment:
    """A one-time payment and what it is used for, in full amounts.

    The uses, from ``repaid`` to ``uninvested``, add up to
    ``gross - tax``. The rules are in ``docs/specs/withdrawals.md``.

    Attributes:
        name: Name of the asset that pays.
        source: The source of the living costs that it counts as if no asset
            can receive it (one of :data:`INCOME_SOURCES`).
        gross: Amount before tax.
        tax: Inheritance tax, or the additional income tax that a payout
            causes.
        repaid: Used to repay debt.
        to_etf: Invested in the ETF assets.
        to_cash: Invested in the regular Cash assets.
        living_costs: Used for the need of the month.
        uninvested: What no asset could receive and no need used.
    """

    name: str
    source: str
    gross: float
    tax: float
    repaid: float = 0.0
    to_etf: float = 0.0
    to_cash: float = 0.0
    living_costs: float = 0.0
    uninvested: float = 0.0


@dataclass(slots=True)
class MonthFlows:
    """The money that moves in one month, as positive amounts.

    The need of a month is ``target + income_tax + social_insurance +
    sale_tax``. The sources, from ``state_pension`` to ``borrowed``, hold only
    what is used, before tax, and add up to the need. Before retirement the
    target is zero, so there they pay only for the charges on the income.

    Attributes:
        target: The inflated monthly withdrawal, which the user has left.
        income_tax: Income tax on the regular income of the month with its
            surcharge, without what a one-time payout causes.
            Negative if the contributions save tax on the salary or on
            the income of the partner.
        social_insurance: Contributions to social insurance.
        state_pension: Used part of the gross state pension.
        vbl_pension: Used part of the gross VBLklassik pensions.
        bav_payout: Used part of the monthly gross payout of the bAVs, and of
            one paid out at once after its tax.
        part_time_income: Used part of the gross part-time income.
        inheritance: Used part of the inheritance after its tax.
        depot_payout: Used part of the monthly gross payout of the
            Altersvorsorgedepot.
        from_etf: Drawn from ETF assets, with ``sale_tax``.
        from_cash: Drawn from Cash assets, also from a Notgroschen.
        borrowed: What nothing could cover.
        sale_tax: Tax on the ETF sale that pays for the rest of the need.
        surplus_repaid: Regular income that is not needed and repaid debt.
        surplus_invested: Regular income that is not needed and was invested.
        gross_income: Gross pensions, monthly payouts and wages.
        income_received: All income from outside the portfolio, before income
            tax and an inheritance after its own tax, booked where it is
            earned, before anything is done with it.
        payout_received: Gross bAV and depot payouts, monthly and at once,
            booked where they leave their balance.
        one_time_tax: Additional income tax that one-time payouts cause and
            bear.
        one_time_credited: What one-time payments repaid of the debt and what
            was invested of them.
        one_time_uninvested: What no asset could receive of them.
        contributions: Paid in from outside before retirement.
        depot_subsidy: State support of an Altersvorsorgedepot.
        growth: Gains and losses of all balances, before tax.
        interest_tax: Tax on the interest of Cash, withheld from it.
        purchases: Prices of the planned purchases, paid or financed.
        tax_on_inheritance: Tax that is withheld from an inheritance before
            it arrives.
        loan_interest: Interest on the loans of financed purchases.
        debt_interest: Interest on debt.
        debt_written_off: Debt above the Privatinsolvenz floor.
    """

    target: float = 0.0
    income_tax: float = 0.0
    social_insurance: float = 0.0
    state_pension: float = 0.0
    vbl_pension: float = 0.0
    bav_payout: float = 0.0
    part_time_income: float = 0.0
    inheritance: float = 0.0
    depot_payout: float = 0.0
    from_etf: float = 0.0
    from_cash: float = 0.0
    borrowed: float = 0.0
    sale_tax: float = 0.0
    surplus_repaid: float = 0.0
    surplus_invested: float = 0.0
    gross_income: float = 0.0
    income_received: float = 0.0
    payout_received: float = 0.0
    one_time_tax: float = 0.0
    one_time_credited: float = 0.0
    one_time_uninvested: float = 0.0
    contributions: float = 0.0
    depot_subsidy: float = 0.0
    growth: float = 0.0
    interest_tax: float = 0.0
    purchases: float = 0.0
    tax_on_inheritance: float = 0.0
    loan_interest: float = 0.0
    debt_interest: float = 0.0
    debt_written_off: float = 0.0


#: Income that pays for the need, in the order it is used.
INCOME_SOURCES = (
    "state_pension",
    "vbl_pension",
    "bav_payout",
    "part_time_income",
    "inheritance",
    "depot_payout",
)
#: What covers the need that the income leaves open, in the order it is used.
ASSET_SOURCES = ("from_cash", "from_etf", "borrowed")
#: Everything that pays for the need.
SOURCES = (*INCOME_SOURCES, *ASSET_SOURCES)
#: What the need consists of.
NEEDS = ("target", "income_tax", "social_insurance", "sale_tax")

#: The components that lead from the opening to the closing wealth of a year,
#: each with its sign.
RECONCILIATION_SIGNS = {
    "contributions": 1,
    "income_received": 1,
    "depot_subsidy": 1,
    "growth": 1,
    "target": -1,
    "income_tax": -1,
    "one_time_tax": -1,
    "social_insurance": -1,
    "taxes_on_sales": -1,
    "interest_tax": -1,
    UNINVESTED_INCOME_COLUMN: -1,
    "purchases": -1,
    "loan_interest": -1,
    "debt_interest": -1,
    "debt_written_off": 1,
}


def yearly_funding(
    cashflow: pd.DataFrame, *, todays_money: bool = False
) -> pd.DataFrame:
    """Return who pays for the need in each year of age.

    Args:
        cashflow: Monthly frame of :func:`finev.forecast.explain_forecast`.
        todays_money: Whether to divide every month by its price level.

    Returns:
        One row per ``age_years`` with a month in retirement: the monthly
        averages of the parts of the need (:data:`NEEDS`), the ``need``, the
        sources, ``gross_income``, ``surplus_repaid``, ``surplus_invested``
        and ``uninvested_income``, the ``interest_tax``, the ``tax_rate`` of
        the year (income tax by gross income, zero without income) and the
        number of ``months`` behind them. One-time payments are not in it,
        except for the part that pays for the need.
    """
    columns = [
        *NEEDS,
        *SOURCES,
        "gross_income",
        "surplus_repaid",
        "surplus_invested",
        UNINVESTED_INCOME_COLUMN,
        "interest_tax",
    ]
    regular = cashflow.assign(
        **{
            UNINVESTED_INCOME_COLUMN: cashflow[UNINVESTED_INCOME_COLUMN]
            - cashflow["one_time_uninvested"]
        }
    )
    retired = regular[regular["retired"]]
    amounts = retired[columns]
    if todays_money:
        amounts = amounts.div(retired["price_level"], axis="index")
    years = amounts.groupby(retired["age_years"])
    # The rate is that of the real amounts of the year, in either money.
    sums = retired.groupby("age_years")[["income_tax", "gross_income"]].sum()
    rate = sums["income_tax"] / sums["gross_income"].where(
        sums["gross_income"] > 0
    )
    yearly = years.mean()
    return yearly.assign(
        need=yearly[list(NEEDS)].sum(axis="columns"),
        tax_rate=rate.fillna(0.0),
        months=years.size(),
    )


def monthly_reconciliation(cashflow: pd.DataFrame) -> pd.DataFrame:
    """Return what leads from one month's wealth to the next.

    Every component is what the engine booked where the money moved. None is
    derived from the change of the total, so ``difference`` is a real check.

    Args:
        cashflow: Monthly frame of :func:`finev.forecast.explain_forecast`.

    Returns:
        One row per month after the first: ``age_years``, ``opening`` and
        ``closing`` total, the components of :data:`RECONCILIATION_SIGNS`
        with their sign, the ``difference`` that they leave unexplained, and
        the ``lost_income``: income and payouts of the month that are neither
        spent on the need nor credited nor reported as uninvested nor the
        tax that a one-time payout bears. It is a
        second check on the same money, by its use instead of by the total.
    """
    amounts = cashflow.assign(
        taxes_on_sales=cashflow["taxes"]
        - cashflow["income_tax"]
        - cashflow["one_time_tax"]
        - cashflow["tax_on_inheritance"]
        - cashflow["interest_tax"],
    )
    used = cashflow[
        [
            *INCOME_SOURCES,
            "surplus_repaid",
            "surplus_invested",
            "one_time_tax",
            "one_time_credited",
            UNINVESTED_INCOME_COLUMN,
        ]
    ].sum(axis="columns")
    signs = pd.Series(RECONCILIATION_SIGNS)
    components = amounts[list(signs.index)] * signs
    opening = cashflow["total"].shift()
    closing = cashflow["total"]
    return components.assign(
        age_years=cashflow["age_years"],
        opening=opening,
        closing=closing,
        difference=closing - opening - components.sum(axis="columns"),
        lost_income=cashflow["income_received"]
        + cashflow["payout_received"]
        - used,
    ).iloc[1:]


def yearly_reconciliation(cashflow: pd.DataFrame) -> pd.DataFrame:
    """Return what leads from the opening to the closing wealth of each year.

    Args:
        cashflow: Monthly frame of :func:`finev.forecast.explain_forecast`.

    Returns:
        The columns of :func:`monthly_reconciliation` per ``age_years``: the
        wealth before its first and after its last month, and the sums in
        between. ``months`` counts the months of the year in the forecast.
    """
    monthly = monthly_reconciliation(cashflow)
    years = monthly.groupby("age_years")
    yearly = years[list(RECONCILIATION_SIGNS)].sum()
    opening = years["opening"].first()
    closing = years["closing"].last()
    return yearly.assign(
        opening=opening,
        closing=closing,
        difference=closing - opening - yearly.sum(axis="columns"),
        lost_income=years["lost_income"].sum(),
        months=years.size(),
    )
