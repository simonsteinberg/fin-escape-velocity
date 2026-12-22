"""Domain models for the wealth forecast app."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum


class AssetType(StrEnum):
    """Enum for supported asset categories."""

    ETF = "ETF"
    BAV = "bAV"
    CASH = "Cash"
    INHERITANCE = "Inheritance"
    VBL_KLASSIK = "VBLklassik"
    INVESTMENT = "Investment"
    ALTERSVORSORGEDEPOT = "Altersvorsorgedepot"
    PART_TIME_INCOME = "Part-time income"


class BAVStrategy(StrEnum):
    """How a bAV is paid out (``docs/specs/bav.md``).

    Attributes:
        MONTHLY: In monthly instalments until the payout end age.
        LUMP_SUM: The whole balance at once in the first payout month.
    """

    MONTHLY = "monthly"
    LUMP_SUM = "lump_sum"


class FilingStatus(StrEnum):
    """How income tax is assessed.

    Attributes:
        SINGLE: One person (Grundtarif).
        MARRIED: A couple assessed together (Splittingtarif).
    """

    SINGLE = "single"
    MARRIED = "married"


class InvestmentKind(StrEnum):
    """How a planned purchase (``AssetType.INVESTMENT``) is paid for.

    Attributes:
        ONE_TIME: Paid in full in the month it happens (e.g. buying a car).
        LONG_TERM: Financed by a loan drawn in that month and repaid with a
            fixed monthly payment until the outstanding balance reaches zero
            (e.g. buying a house on a mortgage).
    """

    ONE_TIME = "one_time"
    LONG_TERM = "long_term"


class DepotPayoutOption(StrEnum):
    """How an Altersvorsorgedepot is paid out (Auszahlungsplan).

    Attributes:
        MONTHLY: The whole capital is paid out in monthly instalments.
        LUMP_SUM: Part of the capital is paid out at once at the payout start
            (Teilkapitalauszahlung), the rest in smaller instalments.
    """

    MONTHLY = "monthly"
    LUMP_SUM = "lump_sum"


class AllocationStrategy(StrEnum):
    """Strategy for allocating post-retirement withdrawals across assets."""

    CASH_FIRST = "cash_first"


class InheritanceRelationship(StrEnum):
    """Heir relationship determining Erbschaftsteuer class and Freibetrag.

    Attributes:
        EHEGATTE: Ehegatten / eingetragene Lebenspartner (Klasse I, 500 000 €).
        KIND: Kinder und Stiefkinder (Klasse I, 400 000 €).
        ENKEL: Enkel (Klasse I, 200 000 €).
        ELTERNTEIL: Eltern (Klasse I, 100 000 €).
        KLASSE_II: Geschwister, Nichten, Neffen etc. (Klasse II, 20 000 €).
        KLASSE_III: Alle übrigen Erben (Klasse III, 20 000 €).
    """

    EHEGATTE = "ehegatte"
    KIND = "kind"
    ENKEL = "enkel"
    ELTERNTEIL = "elternteil"
    KLASSE_II = "klasse_ii"
    KLASSE_III = "klasse_iii"


#: Asset types that carry no running balance. They never appear as a balance
#: column, take no contributions and are skipped by growth and withdrawal;
#: their effect on the forecast is event- or income-based instead (an
#: inheritance credit, a VBLklassik pension, a part-time income, an investment
#: that draws money out of the portfolio). The engine, the chart/table
#: columns and the CLI all key off this one set.
NON_BALANCE_ASSET_TYPES: frozenset[AssetType] = frozenset(
    {
        AssetType.INHERITANCE,
        AssetType.VBL_KLASSIK,
        AssetType.INVESTMENT,
        AssetType.PART_TIME_INCOME,
    }
)

#: Age at which the monthly payout of a bAV ends unless another is entered.
DEFAULT_BAV_PAYOUT_END_AGE = 85

#: Year of the tax and insurance figures in ``config.json``.
DEFAULT_START_YEAR = 2026

DEFAULT_ANNUAL_GAIN_RATES: dict[AssetType, float] = {
    AssetType.ETF: 0.06,
    AssetType.BAV: 0.02,
    AssetType.CASH: 0.005,
    AssetType.INHERITANCE: 0.0,
    # VBLklassik holds no running balance (it is a lifelong income annuity), so
    # this rate is never compounded; it exists only to satisfy the per-asset
    # lookup the engine performs for every asset type.
    AssetType.VBL_KLASSIK: 0.0,
    # Investments hold no running balance either (they are planned purchases,
    # not holdings); the forecast tracks what they cost, not what they are
    # worth. Same reason as above for the placeholder rate.
    AssetType.INVESTMENT: 0.0,
    # The depot is invested in funds without a guarantee, like an ETF.
    AssetType.ALTERSVORSORGEDEPOT: 0.06,
    # Income without a running balance, so again only a placeholder rate.
    AssetType.PART_TIME_INCOME: 0.0,
}


@dataclass(frozen=True)
class UserProfile:
    """User profile inputs for the forecast.

    Attributes:
        current_age_years: Current age in whole years.
        current_age_months: Additional months beyond whole years.
        retirement_age: Retirement age in years.
        end_age: Forecast end age in years.
        currency: Currency code used for display.
        average_inflation_rate: Average annual inflation rate as a decimal.
        debt_interest_rate: Annual interest rate (as a decimal) charged on
            negative total wealth — the cost of borrowing once assets are
            depleted. Compounds monthly on any outstanding debt.
        filing_status: Whether the income tax is that of a single person or
            of a couple assessed together.
        partner_income: Taxable income of the partner in a year, in today's
            euros; it rises with the average inflation rate. Only used for
            ``MARRIED``.
        childless: Whether the childless surcharge of care insurance is due.
        start_year: Calendar year of the forecast start. The tables of the
            tax law for pensions go by calendar years. The callers pass the
            current year; the default is the year of ``config.json``, so that
            a forecast never depends on the clock.
        scenario: Scenario values by field name, for the scenario of the
            total only (see :mod:`finev.uncertainty`); the forecast itself
            ignores them.
    """

    current_age_years: int
    current_age_months: int = 0
    retirement_age: int = 67
    end_age: int = 100
    currency: str = "EUR"
    average_inflation_rate: float = 0.02
    debt_interest_rate: float = 0.08
    filing_status: FilingStatus = FilingStatus.SINGLE
    partner_income: float = 0.0
    childless: bool = False
    start_year: int = DEFAULT_START_YEAR
    scenario: Mapping[str, float] = field(default_factory=dict, hash=False)


@dataclass(frozen=True)
class Asset:
    """Asset definition and cashflow inputs.

    Attributes:
        name: Display name for the asset.
        asset_type: Asset category used for default gain rates.
        current_value: Starting balance for the asset (unused for INHERITANCE).
        initial_cost_basis: Optional cost basis at forecast start.
        annual_gain_rate: Optional annual gain rate override.
        monthly_contribution: Monthly contribution before retirement, at the
            forecast start.
        monthly_contribution_growth_rate: Annual adaption of the monthly
            contribution as a decimal fraction ("Dynamik"). The contribution
            steps up once per completed forecast year; a negative rate shrinks
            it. Must be greater than -100%.
        active: Whether this asset is included in the forecast.
        notgroschen: Whether this Cash asset is a protected emergency buffer
            (CASH only). A Notgroschen is withdrawn from only above
            ``notgroschen_target`` and is not used as an allocation target.
        notgroschen_keep_inflation: Whether ``notgroschen_target`` grows at
            ``notgroschen_inflation_rate`` from the forecast start (CASH
            only). When ``False`` (the default) it stays a fixed euro amount.
        notgroschen_inflation_rate: Annual growth rate of
            ``notgroschen_target`` as a decimal fraction (CASH only). Only has
            an effect while ``notgroschen_keep_inflation`` is set.
        notgroschen_target: Buffer amount in EUR (CASH only). Exactly this
            much of a Notgroschen is protected, so 0 protects nothing; a
            shortfall in retirement is refilled from the ETFs at the last
            monthly contribution.
        bav_strategy: How the bAV is paid out (BAV only, like all ``bav_*``
            fields).
        bav_retirement_age: Age (years) at which the payout begins.
        bav_payout_end_age: Age (years) at which the monthly payout has used
            up the balance (``MONTHLY`` only).
        inheritance_gross_amount: Gross inheritance amount before tax (INHERITANCE only).
        inheritance_age: Age (years) at which the inheritance is received (INHERITANCE only).
        inheritance_relationship: Heir relationship key for tax computation (INHERITANCE only).
        vbl_monthly_pension: Gross monthly VBLklassik pension at the start age, in
            today's euros (VBL_KLASSIK only). VBL holds no balance — this lifelong
            annuity offsets the post-retirement withdrawal need.
        vbl_monthly_growth_per_working_year: Extra gross monthly VBL pension earned
            per additional working year in public service until retirement, in
            today's euros (VBL_KLASSIK only; one Versorgungspunkt per year).
        vbl_start_age: Age (years) at which the VBL pension begins (VBL_KLASSIK only).
        investment_kind: Whether the purchase is paid at once or financed
            (INVESTMENT only).
        investment_amount: Purchase price, i.e. the amount paid in one go for a
            ONE_TIME investment or the loan principal for a LONG_TERM one
            (INVESTMENT only).
        investment_age: Age (years) at which the purchase happens (INVESTMENT
            only).
        investment_interest_rate: Annual interest rate on the outstanding loan
            as a decimal (LONG_TERM investments only).
        investment_monthly_payment: Fixed monthly repayment on the loan, paid
            until the outstanding balance reaches zero (LONG_TERM investments
            only). Must exceed the first month's interest, otherwise the loan
            would never be repaid.
        avd_children: Number of children the user receives Kindergeld for and
            claims the Kinderzulage for (ALTERSVORSORGEDEPOT only, like all
            ``avd_*`` fields).
        avd_child_benefit_end_age: The *user's* age when the Kindergeld ends;
            no Kinderzulage is granted for contribution years starting later.
            ``None`` grants it for as long as contributions are paid.
        avd_contribute_after_retirement: Whether contributions continue after
            a retirement before ``avd_payout_start_age``, paid from the ETF
            and Cash assets until the payout begins.
        avd_payout_option: Monthly payout only, or a one-time payment plus a
            smaller monthly payout.
        avd_lump_sum_ratio: Share of the capital paid out at once
            (``LUMP_SUM`` option only).
        avd_payout_start_age: Age (years) at which the payout begins.
        avd_payout_end_age: Age (years) at which the payout plan has used up
            the capital.
        job_gross_monthly_income: Gross monthly income, before tax and social
            insurance, in today's euros; it rises with the average inflation
            rate (PART_TIME_INCOME only, like all ``job_*`` fields).
        job_start_age: Age (years) at which the income begins. An age at or
            below the current age means that it is already running.
        job_end_age: Age (years) at which the income ends; the last payment
            falls in the month before.
        scenario: Scenario values by field name. Only the scenario of the
            total uses them (see :mod:`finev.uncertainty`).
    """

    name: str
    asset_type: AssetType
    current_value: float
    initial_cost_basis: float | None = None
    annual_gain_rate: float | None = None
    monthly_contribution: float = 0.0
    monthly_contribution_growth_rate: float = 0.0
    active: bool = True
    notgroschen: bool = False
    notgroschen_keep_inflation: bool = False
    notgroschen_inflation_rate: float = 0.0
    notgroschen_target: float = 0.0
    bav_strategy: BAVStrategy = BAVStrategy.LUMP_SUM
    bav_retirement_age: int = 67
    bav_payout_end_age: int = DEFAULT_BAV_PAYOUT_END_AGE
    inheritance_gross_amount: float = 0.0
    inheritance_age: int = 67
    inheritance_relationship: InheritanceRelationship = (
        InheritanceRelationship.KIND
    )
    vbl_monthly_pension: float = 0.0
    vbl_monthly_growth_per_working_year: float = 0.0
    vbl_start_age: int = 67
    investment_kind: InvestmentKind = InvestmentKind.ONE_TIME
    investment_amount: float = 0.0
    investment_age: int = 67
    investment_interest_rate: float = 0.0
    investment_monthly_payment: float = 0.0
    avd_children: int = 0
    avd_child_benefit_end_age: int | None = None
    avd_contribute_after_retirement: bool = False
    avd_payout_option: DepotPayoutOption = DepotPayoutOption.MONTHLY
    avd_lump_sum_ratio: float = 0.3
    avd_payout_start_age: int = 67
    avd_payout_end_age: int = 85
    job_gross_monthly_income: float = 0.0
    job_start_age: int = 60
    job_end_age: int = 67
    scenario: Mapping[str, float] = field(default_factory=dict, hash=False)

    def effective_cost_basis(self) -> float:
        """Return the starting cost basis for this asset.

        Returns:
            Starting cost basis as a float.
        """
        return (
            self.initial_cost_basis
            if self.initial_cost_basis is not None
            else self.current_value
        )

    def effective_annual_gain_rate(self) -> float:
        """Return the annual gain rate, falling back to defaults.

        Returns:
            Annual gain rate as a decimal fraction.
        """
        if self.annual_gain_rate is None:
            return DEFAULT_ANNUAL_GAIN_RATES[self.asset_type]
        return self.annual_gain_rate

    def monthly_contribution_at(self, years_elapsed: int) -> float:
        """Return the monthly contribution after annual adaption.

        The contribution is adapted once per completed forecast year by
        ``monthly_contribution_growth_rate`` (a savings-plan "Dynamik"), so the
        payment stays constant within a year and steps on each anniversary of
        the forecast start (months 12, 24, …).

        The result is floored at zero: a shrinking savings plan may decay
        towards nothing, but a contribution must never turn into a withdrawal.

        Args:
            years_elapsed: Completed years since the forecast start.

        Returns:
            The monthly contribution for that year, never negative.
        """
        if self.monthly_contribution_growth_rate == 0.0:
            return max(self.monthly_contribution, 0.0)
        multiplier = (
            1 + self.monthly_contribution_growth_rate
        ) ** years_elapsed
        return max(self.monthly_contribution * multiplier, 0.0)


@dataclass(frozen=True)
class StatePension:
    """State pension configuration.

    Attributes:
        current_monthly_amount: Current gross monthly state pension value in
            today's currency.
        monthly_growth_per_working_year: Additional gross monthly pension earned
            in the *first* year the user keeps working until retirement.
        start_age: Age (years) when state pension starts, between 63 and 67.
        adjustment_rate: Annual statutory pension adjustment ("Rentenanpassung")
            as a decimal fraction. The accrued pension grows at this rate over
            time, independently of price inflation. When it is below
            ``UserProfile.average_inflation_rate`` the pension loses real value.
        salary_growth_rate: Average annual salary increase as a decimal
            fraction. Each working year earns pension in proportion to that
            year's salary, so a growing salary earns progressively more; 0
            (the default) keeps every working year worth the same. Must be
            greater than -100%.
        annual_income: Gross salary of a year in today's euros, before a
            retirement. The salary itself is not part of the forecast; it
            decides how much tax other income on top of it costs.
        scenario: Scenario values by field name. Only the scenario of the
            total uses them (see :mod:`finev.uncertainty`).
    """

    current_monthly_amount: float = 0.0
    monthly_growth_per_working_year: float = 0.0
    start_age: int = 67
    adjustment_rate: float = 0.01
    salary_growth_rate: float = 0.0
    annual_income: float = 0.0
    scenario: Mapping[str, float] = field(default_factory=dict, hash=False)


@dataclass(frozen=True)
class WithdrawalPlan:
    """Withdrawal configuration for retirement.

    Attributes:
        monthly_withdrawal: What the user has left each month in retirement,
            after tax and after health and care insurance.
        allocation_strategy: Order in which the assets pay. Every draw takes
            Cash before it sells an ETF; there is no other strategy.
        state_pension: Optional state pension inputs.
        scenario: Scenario values by field name, such as
            ``monthly_withdrawal``. Only the scenario of the total uses them
            (see :mod:`finev.uncertainty`).
    """

    monthly_withdrawal: float = 0.0
    allocation_strategy: AllocationStrategy = AllocationStrategy.CASH_FIRST
    state_pension: StatePension | None = None
    scenario: Mapping[str, float] = field(default_factory=dict, hash=False)


#: Domain types that carry scenario values.
type WithScenario = UserProfile | Asset | StatePension | WithdrawalPlan


def entered[T: WithScenario](item: T) -> T:
    """Return the item without scenario values, also in a state pension.

    Args:
        item: A profile, asset, state pension or withdrawal plan.

    Returns:
        The item with the entered values only.
    """
    if isinstance(item, WithdrawalPlan) and item.state_pension is not None:
        item = replace(item, state_pension=entered(item.state_pension))
    if not item.scenario:
        return item
    return replace(item, scenario={})


def with_scenario[T: WithScenario](item: T) -> T:
    """Return the item with its scenario values in place of the entered ones.

    Args:
        item: A profile, asset, state pension or withdrawal plan.

    Returns:
        The item with every scenario value applied and none left; a state
        pension of a withdrawal plan gets its own scenario values.
    """
    if isinstance(item, WithdrawalPlan) and item.state_pension is not None:
        item = replace(item, state_pension=with_scenario(item.state_pension))
    if not item.scenario:
        return item
    return replace(item, **item.scenario, scenario={})  # type: ignore[arg-type]
