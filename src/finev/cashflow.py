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


@dataclass(slots=True)
class MonthFlows:
    """The money that moves in one month, as positive amounts.

    Living costs in retirement. The sources, from ``state_pension`` to
    ``borrowed``, hold only what is used, after tax, and add up to ``target``.

    Attributes:
        target: The inflated withdrawal target.
        state_pension: Used part of the net state pension.
        vbl_pension: Used part of the net VBLklassik pensions.
        bav_payout: Used part of the net payout of the bAVs.
        part_time_income: Used part of the part-time income.
        inheritance: Used part of the net inheritance.
        depot_payout: Used part of the net Altersvorsorgedepot payout.
        from_etf: Drawn from ETF assets, less ``sale_tax``.
        from_cash: Drawn from Cash assets, also from a Notgroschen.
        borrowed: What nothing could cover.
        sale_tax: Tax on the ETF sale for the living costs.
        surplus_repaid: Surplus income that repaid debt.
        surplus_invested: Surplus income that was invested.
        income_received: All net income of the month from outside the
            portfolio, so without :data:`PAYOUT_SOURCES`, booked where it is
            earned, before anything is done with it.
        contributions: Paid in from outside before retirement.
        income_added: Income from outside the portfolio that was invested or
            repaid debt.
        uninvested_payout: Net bAV payout that no asset could receive. It
            leaves the wealth.
        depot_subsidy: State support of an Altersvorsorgedepot.
        growth: Gains and losses of all balances.
        purchases: Prices of the planned purchases, paid or financed.
        tax_on_income: The part of the month's taxes that is withheld from
            income from outside the portfolio before it arrives
            (inheritance).
        loan_interest: Interest on the loans of financed purchases.
        debt_interest: Interest on debt.
        debt_written_off: Debt above the Privatinsolvenz floor.
    """

    target: float = 0.0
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
    income_received: float = 0.0
    contributions: float = 0.0
    income_added: float = 0.0
    uninvested_payout: float = 0.0
    depot_subsidy: float = 0.0
    growth: float = 0.0
    purchases: float = 0.0
    tax_on_income: float = 0.0
    loan_interest: float = 0.0
    debt_interest: float = 0.0
    debt_written_off: float = 0.0


#: Income that pays for the living costs, in the order it is used.
INCOME_SOURCES = (
    "state_pension",
    "vbl_pension",
    "bav_payout",
    "part_time_income",
    "inheritance",
    "depot_payout",
)
#: The income that comes out of the user's own assets, so that spending it
#: lowers the wealth.
PAYOUT_SOURCES = ("bav_payout", "depot_payout")
#: What covers the need that the income leaves open.
ASSET_SOURCES = ("from_etf", "from_cash", "borrowed")
#: Everything that pays for the living costs.
SOURCES = (*INCOME_SOURCES, *ASSET_SOURCES)

#: The components that lead from the opening to the closing wealth of a year,
#: each with its sign.
RECONCILIATION_SIGNS = {
    "contributions": 1,
    "income_added": 1,
    "depot_subsidy": 1,
    "growth": 1,
    "living_costs": -1,
    "bav_payout": -1,
    "depot_payout": -1,
    "uninvested_payout": -1,
    "purchases": -1,
    "taxes_on_assets": -1,
    "loan_interest": -1,
    "debt_interest": -1,
    "debt_written_off": 1,
}


def yearly_funding(
    cashflow: pd.DataFrame, *, todays_money: bool = False
) -> pd.DataFrame:
    """Return who pays for the living costs in each year of age.

    Args:
        cashflow: Monthly frame of :func:`finev.forecast.explain_forecast`.
        todays_money: Whether to divide every month by its price level.

    Returns:
        One row per ``age_years`` with a month in retirement: the monthly
        averages of the target, the sources, ``sale_tax``, ``surplus_repaid``,
        ``surplus_invested`` and ``uninvested_income``, and the number of
        ``months`` behind them.
    """
    columns = [
        "target",
        *SOURCES,
        "sale_tax",
        "surplus_repaid",
        "surplus_invested",
        UNINVESTED_INCOME_COLUMN,
    ]
    retired = cashflow[cashflow["retired"]]
    amounts = retired[columns]
    if todays_money:
        amounts = amounts.div(retired["price_level"], axis="index")
    years = amounts.groupby(retired["age_years"])
    return years.mean().assign(months=years.size())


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
        the ``lost_income``: received from outside, but neither spent on
        living costs nor credited nor reported as uninvested. Such income
        never reaches the total, so ``difference`` cannot show it.
    """
    living_costs = cashflow[list(ASSET_SOURCES)].sum(axis="columns")
    amounts = cashflow.assign(
        living_costs=living_costs,
        taxes_on_assets=cashflow["taxes"] - cashflow["tax_on_income"],
    )
    # A payout comes out of the total, so ``difference`` covers it.
    spent_income = cashflow[
        [source for source in INCOME_SOURCES if source not in PAYOUT_SOURCES]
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
        - spent_income
        - cashflow["income_added"]
        - (cashflow[UNINVESTED_INCOME_COLUMN] - cashflow["uninvested_payout"]),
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
