"""Forecast engine for monthly wealth projections."""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field, fields, replace
from functools import lru_cache
from typing import TYPE_CHECKING

import pandas as pd

from finev.altersvorsorge import (
    DepotLedger,
    TaxSaving,
    contribution_stop,
    contribution_year,
    plan_instalment,
)
from finev.cashflow import (
    SOCIAL_INSURANCE_COLUMN,
    UNINVESTED_INCOME_COLUMN,
    MonthFlows,
    OneTimePayment,
)
from finev.config import get_config
from finev.income_tax import state_pension_tax_free
from finev.models import (
    NON_BALANCE_ASSET_TYPES,
    AllocationStrategy,
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    FilingStatus,
    InheritanceRelationship,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
    WithScenario,
    with_scenario,
)
from finev.pension import FULL_PENSION_AGE, accrued_pension_growth
from finev.tax_year import (
    MonthIncome,
    Person,
    YearCharges,
    split_jobs,
    year_charges,
)

if TYPE_CHECKING:
    from finev.config import FinevConfig

#: Column with the allowances and the tax refund of an Altersvorsorgedepot in
#: the month they are credited; present only while such a depot is active.
DEPOT_SUBSIDY_COLUMN = "depot_subsidy"

#: Living costs below this sum over the whole plan do not count as borrowed,
#: and surplus income below it does not count as uninvested: no smaller amount
#: can be paid, and rounding errors must not count.
_SMALLEST_PAYMENT = 0.01


@dataclass(frozen=True)
class ForecastMetadata:
    """Derived timeline boundaries for the forecast.

    Attributes:
        start_age_months: Age in months at forecast start.
        end_age_months: Age in months at forecast end.
        retirement_age_months: Retirement age in months.
    """

    start_age_months: int
    end_age_months: int
    retirement_age_months: int


def _allocate_amount(
    amount: float,
    indices: list[int],
    balances: list[float],
) -> list[tuple[int, float]]:
    """Allocate an amount across target assets by balance weight."""
    if amount <= 0 or not indices:
        return []
    total_balance = sum(balances[index] for index in indices)
    if total_balance > 0:
        return [
            (index, amount * (balances[index] / total_balance))
            for index in indices
        ]
    share = amount / len(indices)
    return [(index, share) for index in indices]


#: Earliest and latest start age of the state pension that the engine takes.
STATE_PENSION_MIN_START_AGE = 63
STATE_PENSION_MAX_START_AGE = 67


@lru_cache(maxsize=256)
def annual_to_monthly_rate(annual_rate: float) -> float:
    """Convert an annual rate to an effective monthly rate.

    Args:
        annual_rate: Annual rate as a decimal fraction.

    Returns:
        Effective monthly rate as a decimal fraction.
    """
    return (1 + annual_rate) ** (1 / 12) - 1


def _compound_growth_multiplier(
    annual_rate: float,
    months_since_start: int,
) -> float:
    """Return the cumulative compound multiplier for a number of months.

    Used both for price inflation (on the withdrawal target) and for the
    statutory pension adjustment (on the accrued state pension).

    Args:
        annual_rate: Annual growth rate as a decimal fraction.
        months_since_start: Number of months since the forecast start.

    Returns:
        Compound multiplier to apply to a today's-currency amount.
    """
    monthly_rate = annual_to_monthly_rate(annual_rate)
    return (1 + monthly_rate) ** months_since_start


def price_levels(profile: UserProfile, month_index: pd.Series) -> pd.Series:
    """Return the price level of months relative to the forecast start.

    Args:
        profile: User profile with the average inflation rate.
        month_index: Months since the forecast start.

    Returns:
        Price level of each month, with the index of ``month_index``. An
        amount of that month divided by it is in today's money.
    """
    return month_index.map(
        lambda months: _compound_growth_multiplier(
            profile.average_inflation_rate, months
        )
    )


def _validate_profile(profile: UserProfile) -> ForecastMetadata:
    """Validate user profile inputs and derive timeline metadata.

    Args:
        profile: User profile values for the forecast.

    Returns:
        Derived metadata used to build the monthly timeline.

    Raises:
        ValueError: If any profile input is invalid.
    """
    if profile.current_age_years < 0:
        raise ValueError("Current age must be non-negative")
    if not 0 <= profile.current_age_months <= 11:
        raise ValueError("Current age months must be between 0 and 11")
    if profile.retirement_age < 0:
        raise ValueError("Retirement age must be non-negative")
    if profile.end_age <= 0:
        raise ValueError("End age must be positive")
    if profile.end_age < profile.retirement_age:
        raise ValueError("End age must be at or after retirement age")
    if profile.average_inflation_rate <= -1:
        raise ValueError("Average inflation rate must be greater than -100%")
    if profile.debt_interest_rate < 0:
        raise ValueError("Debt interest rate must be non-negative")
    if not profile.partner_income >= 0:
        raise ValueError("Partner income must be non-negative")
    try:
        FilingStatus(profile.filing_status)
    except ValueError as exc:
        valid = ", ".join(status.value for status in FilingStatus)
        raise ValueError(f"Filing status must be one of: {valid}") from exc
    if profile.start_year <= 0:
        raise ValueError("Start year must be positive")

    start_age_months = (
        profile.current_age_years * 12 + profile.current_age_months
    )
    end_age_months = profile.end_age * 12
    retirement_age_months = profile.retirement_age * 12

    if end_age_months <= start_age_months:
        raise ValueError("End age must be after current age")

    return ForecastMetadata(
        start_age_months=start_age_months,
        end_age_months=end_age_months,
        retirement_age_months=retirement_age_months,
    )


def _validate_investment(asset: Asset) -> None:
    """Validate one planned purchase (``AssetType.INVESTMENT``).

    Args:
        asset: The investment asset to check.

    Raises:
        ValueError: If the kind is unknown, the amount or age is negative, or a
            financed purchase carries loan terms that never repay it.
    """
    try:
        kind = InvestmentKind(asset.investment_kind)
    except ValueError as exc:
        valid = ", ".join(item.value for item in InvestmentKind)
        raise ValueError(
            f"Asset '{asset.name}' investment kind must be one of: {valid}"
        ) from exc
    if asset.investment_amount < 0:
        raise ValueError(
            f"Asset '{asset.name}' investment amount must be non-negative"
        )
    if asset.investment_age < 0:
        raise ValueError(
            f"Asset '{asset.name}' investment age must be non-negative"
        )
    if kind != InvestmentKind.LONG_TERM or asset.investment_amount <= 0:
        return
    if asset.investment_interest_rate < 0:
        raise ValueError(
            f"Asset '{asset.name}' investment interest rate must be "
            "non-negative"
        )
    if asset.investment_monthly_payment <= 0:
        raise ValueError(
            f"Asset '{asset.name}' investment monthly payment must be positive"
        )
    # A payment that does not even cover the first month's interest leaves the
    # loan growing forever, so the plan is rejected rather than projected.
    first_interest = asset.investment_amount * annual_to_monthly_rate(
        asset.investment_interest_rate
    )
    if asset.investment_monthly_payment <= first_interest:
        raise ValueError(
            f"Asset '{asset.name}' investment monthly payment "
            f"({asset.investment_monthly_payment:.2f}) must exceed the first "
            f"month's interest ({first_interest:.2f}); the loan would never "
            "be repaid"
        )


def _validate_part_time_income(asset: Asset) -> None:
    """Validate one part-time income (``AssetType.PART_TIME_INCOME``).

    Args:
        asset: The active part-time income to check.

    Raises:
        ValueError: If the amount is negative or not finite, the start age is
            negative, or the end age does not come after the start age.
    """
    label = f"Asset '{asset.name}'"
    if not math.isfinite(asset.job_gross_monthly_income):
        raise ValueError(f"{label} monthly income must be a finite number")
    if asset.job_gross_monthly_income < 0:
        raise ValueError(f"{label} monthly income must be non-negative")
    if asset.job_start_age < 0:
        raise ValueError(f"{label} income start age must be non-negative")
    if asset.job_end_age <= asset.job_start_age:
        raise ValueError(
            f"{label} income end age ({asset.job_end_age}) must be greater "
            f"than the start age ({asset.job_start_age})"
        )


def _validate_depot(asset: Asset) -> None:
    """Validate the Altersvorsorgedepot inputs against the legal limits.

    Args:
        asset: The active depot asset to check.

    Raises:
        ValueError: If the contribution, the payout plan or a rate is outside
            what the law (``AVD_*`` in ``config.json``) allows.
    """
    rules = get_config().avd
    label = f"Asset '{asset.name}'"
    yearly = asset.monthly_contribution * 12
    if yearly > rules.hoechsteinzahlung_euro:
        raise ValueError(
            f"{label} may take at most {rules.hoechsteinzahlung_euro:,.0f} "
            f"per year ({rules.hoechsteinzahlung_euro / 12:,.0f} per month) "
            "in own contributions"
        )
    if asset.avd_children < 0:
        raise ValueError(f"{label} number of children must be non-negative")
    if (asset.avd_child_benefit_end_age or 0) < 0:
        raise ValueError(f"{label} Kindergeld end age must be non-negative")
    try:
        option = DepotPayoutOption(asset.avd_payout_option)
    except ValueError as exc:
        valid = ", ".join(item.value for item in DepotPayoutOption)
        raise ValueError(
            f"{label} payout option must be one of: {valid}"
        ) from exc
    max_ratio = rules.teilkapitalauszahlung_max_anteil
    if option == DepotPayoutOption.LUMP_SUM and not (
        0 <= asset.avd_lump_sum_ratio <= max_ratio
    ):
        raise ValueError(
            f"{label} one-time payment must be between 0% and {max_ratio:.0%} "
            "of the capital"
        )
    earliest = rules.auszahlungsbeginn_min_alter
    latest = rules.auszahlungsbeginn_max_alter
    if not earliest <= asset.avd_payout_start_age <= latest:
        raise ValueError(
            f"{label} payout must start between age {earliest} and {latest}"
        )
    if asset.avd_payout_end_age < rules.auszahlungsplan_ende_min_alter:
        raise ValueError(
            f"{label} payout plan must not end before age "
            f"{rules.auszahlungsplan_ende_min_alter}"
        )


def _validate_assets(assets: Iterable[Asset]) -> list[Asset]:
    """Validate asset inputs and normalize into a list.

    Args:
        assets: Iterable of asset definitions.

    Returns:
        Normalized list of assets.

    Raises:
        ValueError: If assets are missing or invalid.
    """
    assets_list = list(assets)
    if not assets_list:
        raise ValueError("At least one asset is required")

    seen_names: set[str] = set()
    for asset in assets_list:
        name = asset.name.strip()
        if not name:
            raise ValueError("Asset name must not be empty")
        normalized = name.casefold()
        if normalized in seen_names:
            raise ValueError(f"Duplicate asset name: {asset.name}")
        seen_names.add(normalized)

        if asset.asset_type == AssetType.INHERITANCE:
            if asset.inheritance_gross_amount < 0:
                raise ValueError(
                    f"Asset '{asset.name}' inheritance amount must be non-negative"
                )
            if asset.inheritance_age < 0:
                raise ValueError(
                    f"Asset '{asset.name}' inheritance age must be non-negative"
                )
            try:
                InheritanceRelationship(asset.inheritance_relationship)
            except ValueError as exc:
                valid = ", ".join(r.value for r in InheritanceRelationship)
                raise ValueError(
                    f"Asset '{asset.name}' inheritance relationship must be one of: "
                    f"{valid}"
                ) from exc
            continue

        if asset.asset_type == AssetType.VBL_KLASSIK:
            if asset.vbl_monthly_pension < 0:
                raise ValueError(
                    f"Asset '{asset.name}' VBL monthly pension must be "
                    "non-negative"
                )
            if asset.vbl_monthly_growth_per_working_year < 0:
                raise ValueError(
                    f"Asset '{asset.name}' VBL growth per working year must be "
                    "non-negative"
                )
            if asset.vbl_start_age < 0:
                raise ValueError(
                    f"Asset '{asset.name}' VBL start age must be non-negative"
                )
            continue

        if asset.asset_type == AssetType.INVESTMENT:
            _validate_investment(asset)
            continue

        if asset.asset_type == AssetType.PART_TIME_INCOME:
            if asset.active:
                _validate_part_time_income(asset)
            continue

        if asset.current_value < 0:
            raise ValueError(
                f"Asset '{asset.name}' current value must be non-negative"
            )
        if asset.monthly_contribution < 0:
            raise ValueError(
                f"Asset '{asset.name}' monthly contribution must be non-negative"
            )
        if asset.notgroschen and asset.asset_type != AssetType.CASH:
            raise ValueError(
                f"Asset '{asset.name}' can only be a Notgroschen if it is a "
                "Cash asset"
            )
        if asset.notgroschen_inflation_rate <= -1:
            raise ValueError(
                f"Asset '{asset.name}' Notgroschen inflation rate must be "
                "greater than -100%"
            )
        if asset.notgroschen_target < 0:
            raise ValueError(
                f"Asset '{asset.name}' buffer amount must be non-negative"
            )
        if asset.monthly_contribution_growth_rate <= -1:
            raise ValueError(
                f"Asset '{asset.name}' contribution growth rate must be "
                "greater than -100%"
            )
        if asset.annual_gain_rate is not None and asset.annual_gain_rate <= -1:
            raise ValueError(
                f"Asset '{asset.name}' annual gain rate must be greater than -100%"
            )
        if (
            asset.initial_cost_basis is not None
            and asset.initial_cost_basis < 0
        ):
            raise ValueError(
                f"Asset '{asset.name}' cost basis must be non-negative"
            )
        if asset.asset_type == AssetType.ALTERSVORSORGEDEPOT and asset.active:
            _validate_depot(asset)
        if asset.asset_type == AssetType.BAV:
            try:
                BAVStrategy(asset.bav_strategy)
            except ValueError as exc:
                valid_strategies = ", ".join(
                    strategy.value for strategy in BAVStrategy
                )
                raise ValueError(
                    f"Asset '{asset.name}' bAV strategy must be one of: "
                    f"{valid_strategies}"
                ) from exc
            if asset.bav_retirement_age < 0:
                raise ValueError(
                    f"Asset '{asset.name}' bAV retirement age must be "
                    "non-negative"
                )
            if (
                asset.active
                and asset.bav_strategy == BAVStrategy.MONTHLY
                and asset.bav_payout_end_age <= asset.bav_retirement_age
            ):
                raise ValueError(
                    f"Asset '{asset.name}' bAV payout end age "
                    f"({asset.bav_payout_end_age}) must be greater than the "
                    f"bAV retirement age ({asset.bav_retirement_age})"
                )

    return assets_list


def _validate_withdrawal(withdrawal: WithdrawalPlan) -> None:
    """Validate withdrawal configuration.

    Args:
        withdrawal: Withdrawal plan configuration.

    Raises:
        ValueError: If the withdrawal plan is invalid.
    """
    if withdrawal.monthly_withdrawal < 0:
        raise ValueError("Monthly withdrawal must be non-negative")
    if withdrawal.allocation_strategy != AllocationStrategy.CASH_FIRST:
        raise ValueError("Only Cash-first withdrawal allocation is supported")
    state_pension = withdrawal.state_pension
    if state_pension is None:
        return
    if state_pension.current_monthly_amount < 0:
        raise ValueError("State pension amount must be non-negative")
    if state_pension.monthly_growth_per_working_year < 0:
        raise ValueError("State pension growth must be non-negative")
    if not (
        STATE_PENSION_MIN_START_AGE
        <= state_pension.start_age
        <= STATE_PENSION_MAX_START_AGE
    ):
        raise ValueError(
            "State pension start age must be between "
            f"{STATE_PENSION_MIN_START_AGE} and {STATE_PENSION_MAX_START_AGE}"
        )
    if state_pension.adjustment_rate <= -1:
        raise ValueError("State pension adjustment rate must be above -100%")
    if state_pension.salary_growth_rate <= -1:
        raise ValueError("Salary growth rate must be greater than -100%")
    if state_pension.annual_income < 0:
        raise ValueError("Annual income must be non-negative")


def _check_scenario_values(item: WithScenario, label: str) -> None:
    """Check that every scenario value names a number field and is a number.

    Args:
        item: The profile, asset, state pension or withdrawal plan.
        label: Name of the item for the error message.

    Raises:
        ValueError: If a scenario value is not a finite number, is not a whole
            number where the field holds one, or names no number field.
    """
    for name, value in item.scenario.items():
        entered_value = getattr(item, name, "")
        if name == "scenario" or not (
            entered_value is None
            or (
                isinstance(entered_value, int | float)
                and not isinstance(entered_value, bool)
            )
        ):
            raise ValueError(f"{label} has no number field '{name}'")
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(
                f"{label} scenario value of '{name}' must be a number"
            )
        if not math.isfinite(value):
            raise ValueError(
                f"{label} scenario value of '{name}' must be a finite number"
            )
        if isinstance(entered_value, int) and not isinstance(value, int):
            raise ValueError(
                f"{label} scenario value of '{name}' must be a whole number"
            )


def _validate_scenario(
    profile: UserProfile,
    assets: list[Asset],
    withdrawal: WithdrawalPlan,
) -> None:
    """Validate the scenario values with the rules of the entered ones.

    The forecast never uses them; it only refuses inputs whose scenario could
    not run. The scenario values of an inactive asset are not checked.

    Args:
        profile: User profile, with its scenario values.
        assets: Asset definitions, with their scenario values.
        withdrawal: Withdrawal plan, with its scenario values and those of
            the state pension.

    Raises:
        ValueError: If a scenario value is not a number or breaks a rule.
    """
    active = [asset for asset in assets if asset.active]
    pension = withdrawal.state_pension
    items: list[tuple[WithScenario, str]] = [
        (profile, "Profile"),
        (withdrawal, "Withdrawal"),
        *((asset, f"Asset '{asset.name}'") for asset in active),
    ]
    if pension is not None:
        items.append((pension, "State pension"))
    if not any(item.scenario for item, _ in items):
        return
    for item, label in items:
        _check_scenario_values(item, label)
    try:
        _validate_profile(with_scenario(profile))
        _validate_assets(
            [
                with_scenario(asset) if asset.active else asset
                for asset in assets
            ]
        )
        _validate_withdrawal(with_scenario(withdrawal))
    except ValueError as error:
        raise ValueError(f"Scenario: {error}") from None


def _working_years_so_far(
    metadata: ForecastMetadata,
    age_months: int,
) -> float:
    """Return whole-plus-fractional working years accrued by this month.

    Working-year pension growth accrues only while the user is working: from the
    forecast start until retirement. Capping at the current month makes the
    accrual progressive during a pension that starts before retirement (the
    user has not yet worked the remaining years), while leaving the
    post-retirement value at the full to-retirement window.
    """
    worked_months = (
        min(age_months, metadata.retirement_age_months)
        - metadata.start_age_months
    )
    return max(worked_months, 0) / 12


def _state_pension_for_month(
    metadata: ForecastMetadata,
    state_pension: StatePension | None,
    age_months: int,
    config: FinevConfig,
) -> float:
    """Return the gross monthly state pension for the given month."""
    if state_pension is None:
        return 0.0
    if age_months < state_pension.start_age * 12:
        return 0.0
    working_years = _working_years_so_far(metadata, age_months)
    accrued_monthly_pension = (
        state_pension.current_monthly_amount
        + accrued_pension_growth(
            state_pension.monthly_growth_per_working_year,
            state_pension.salary_growth_rate,
            working_years,
        )
    )
    months_since_start = age_months - metadata.start_age_months
    adjustment_multiplier = _compound_growth_multiplier(
        state_pension.adjustment_rate,
        months_since_start,
    )
    reduction_years = max(67 - state_pension.start_age, 0)
    reduction_factor = 1 - (
        config.drv.rentenabschlag_pro_jahr * reduction_years
    )
    return accrued_monthly_pension * adjustment_multiplier * reduction_factor


def _vbl_pension_for_month(
    metadata: ForecastMetadata,
    vbl_assets: list[Asset],
    age_months: int,
) -> float:
    """Return the combined gross monthly VBLklassik pension for the given month.

    Each active VBLklassik asset pays a lifelong gross monthly pension once its
    start age is reached, plus any pension accrued from additional working years
    in public service. Unlike the DRV state pension, the VBL pension is **not
    inflation-compensated**: it stays nominal at its today's-euro value, so its
    real value erodes against the inflation-indexed withdrawal target. No
    early-retirement reduction is applied.

    Args:
        metadata: Derived timeline boundaries.
        vbl_assets: Active VBLklassik assets contributing pension income.
        age_months: Age in months for the current forecast month.

    Returns:
        Combined gross monthly VBL pension in (nominal) euros.
    """
    working_years = _working_years_so_far(metadata, age_months)
    total = 0.0
    for asset in vbl_assets:
        if age_months < asset.vbl_start_age * 12:
            continue
        total += asset.vbl_monthly_pension + (
            working_years * asset.vbl_monthly_growth_per_working_year
        )
    return total


@dataclass(frozen=True)
class _InvestmentPlan:
    """An active planned purchase and, when financed, its loan terms.

    Attributes:
        index: Position of the asset in the run's asset list; also the key
            under which the outstanding loan is tracked in the monthly state.
        asset: The INVESTMENT asset itself.
        monthly_interest_rate: Effective monthly rate derived from the asset's
            annual loan interest rate (zero for one-time investments).
    """

    index: int
    asset: Asset
    monthly_interest_rate: float


@dataclass(frozen=True)
class _DepotPlan:
    """The active Altersvorsorgedepot with its resolved timeline and rates.

    Attributes:
        index: Position of the depot in the run's asset list.
        asset: The depot asset itself.
        contribution_stop: Age in months from which nothing is paid in (see
            :func:`~finev.altersvorsorge.contribution_stop`).
        payout_start: Age in months of the first payout in this forecast. A
            payout already running (or due) at the forecast start begins in
            the first simulated month.
        payout_end: Age in months at which the plan is used up; the last
            payout falls in the month before.
        lump_sum_ratio: Share paid out at once at ``payout_start``; zero for
            the monthly option or when the payout began in the past.
    """

    index: int
    asset: Asset
    contribution_stop: int
    payout_start: int
    payout_end: int
    lump_sum_ratio: float


@dataclass(frozen=True)
class _BavPlan:
    """The payout of one active bAV with its resolved timeline.

    Attributes:
        index: Position of the bAV in the run's asset list.
        contribution_stop: Age in months from which nothing is paid in.
        payout_start: Age in months of the first payout in this forecast.
        payout_end: Age in months at which the balance is used up. A payout
            at once is a plan of one month.
        kind: Whether it is a monthly payout or the whole balance at once,
            which decides how its contributions are spread.
    """

    index: int
    contribution_stop: int
    payout_start: int
    payout_end: int
    kind: BAVStrategy


@dataclass(frozen=True)
class _EngineParams:
    """Immutable per-run context shared by every monthly step.

    Grouping the fixed inputs and derived lookups into one object keeps the step
    functions to two arguments (params + mutable state) instead of a dozen.
    """

    profile: UserProfile
    metadata: ForecastMetadata
    withdrawal: WithdrawalPlan
    config: FinevConfig
    assets_list: list[Asset]
    monthly_rates: list[float]
    etf_indices: list[int]
    cash_indices: list[int]
    # Asset that receives state pension paid while still working (before
    # retirement): the highest-gain-rate ETF, or the highest-rate Cash asset
    # when no ETF exists, or None when neither is present.
    pension_target_index: int | None
    # Active inheritances with an amount.
    inheritances: list[Asset]
    # Active VBLklassik assets paying lifelong pension income.
    vbl_assets: list[Asset]
    # Active part-time incomes that pay at least once within the plan.
    part_time_incomes: list[Asset]
    # Active Notgroschen buffers as (index, asset); withdrawn from only above
    # their buffer amount.
    notgroschen_indices: list[tuple[int, Asset]]
    # All active Cash accounts, also a Notgroschen: their interest is taxed.
    interest_indices: list[int]
    # Active planned purchases with their (pre-computed) loan interest rate.
    investment_plans: list[_InvestmentPlan]
    # The active Altersvorsorgedepot, if there is one.
    depot: _DepotPlan | None
    # The payout of every active bAV.
    bav_plans: list[_BavPlan]
    capital_gains_tax_rate: float
    etf_taxable_share: float
    savers_allowance: float
    debt_monthly_rate: float
    insolvency_floor: float
    # Tax-free part of the state pension of a month, fixed for life.
    pension_tax_free: float
    # Calendar year that fixes the relief for people above 64.
    relief_year: int


@dataclass(slots=True)
class _OneTimePayout:
    """A payout at once of a bAV or a depot, fixed for a tax year.

    Attributes:
        index: Index of the asset that pays.
        source: ``"bav_payout"`` or ``"depot_payout"``, as in
            :class:`~finev.cashflow.OneTimePayment`.
        gross: Amount before tax.
        taxable: Its part that counts as income.
        tax: Additional income tax of the year that it bears.
    """

    index: int
    source: str
    gross: float
    taxable: float
    tax: float = 0.0


@dataclass(slots=True)
class _MonthPlan:
    """The income and the charges of one month, fixed for a tax year.

    Attributes:
        price_level: Price level relative to the forecast start.
        state_pension: Gross state pension.
        vbl_pension: Gross VBLklassik pensions.
        wages: Gross wage of each part-time income.
        bav_payouts: Gross payout of each bAV that pays monthly, by asset
            index.
        depot_payout: Gross monthly payout of the Altersvorsorgedepot.
        depot_taxable: Its taxable part.
        one_time_payouts: Payouts at once, first those of the bAVs.
        income_tax: Income tax withheld in the month from the regular income.
        insurance: Contributions to social insurance of the month.
    """

    price_level: float = 1.0
    state_pension: float = 0.0
    vbl_pension: float = 0.0
    wages: tuple[float, ...] = ()
    bav_payouts: dict[int, float] = field(default_factory=dict)
    depot_payout: float = 0.0
    depot_taxable: float = 0.0
    one_time_payouts: list[_OneTimePayout] = field(default_factory=list)
    income_tax: float = 0.0
    insurance: float = 0.0


@dataclass
class _MonthlyState:
    """Mutable state evolving across the monthly timeline.

    ``balances``, ``cost_bases``, ``remaining_allowance`` and ``debt`` carry
    over from month to month. ``taxes``, ``net_cashflow``, ``depot_subsidy``,
    ``insurance`` and ``uninvested_income`` accumulate within a single month and
    are reset by the caller at the start of each month.

    ``unplaced`` holds the one-time payments of the month that no asset could
    receive in full, until :func:`_apply_income` uses them.

    ``payments`` collects all one-time payments of a run with
    ``records_flows``, each with its age in months.

    ``flows`` explains the month (:class:`~finev.cashflow.MonthFlows`). The
    steps always book into it, but only a run with ``records_flows`` starts a
    new record every month; elsewhere its content has no meaning.

    ``debt`` is the outstanding borrowed amount (a non-negative number) that
    accrues once withdrawals exhaust the assets; total wealth is the asset sum
    minus this debt, so it may be negative. ``borrowed_living_costs`` adds up
    the part of it that paid for living costs, with their tax and insurance.
    It only ever grows: neither a repayment nor the insolvency floor undoes
    that the money was borrowed.

    ``month_plans`` holds the income and the charges of the running tax year
    by age in months, ``years`` the charges of every tax year so far by age.
    ``capital_income`` adds up the taxable gains of the ETF sales and the
    interest on Cash of the running tax year, ``last_capital_income`` holds
    that of the year before. ``remaining_allowance`` is what both have left of
    the saver's allowance of the year.
    """

    balances: list[float]
    cost_bases: list[float]
    remaining_allowance: float
    # Subsidy and tax bookkeeping of the Altersvorsorgedepot.
    depot_ledger: DepotLedger
    # Outstanding balance of each financed investment's loan, keyed by asset
    # index; entries appear in the purchase month and are dropped to zero once
    # the loan is repaid.
    loan_balances: dict[int, float] = field(default_factory=dict)
    # Monthly payout of each bAV as fixed at its last review, by asset index.
    bav_instalments: dict[int, float] = field(default_factory=dict)
    debt: float = 0.0
    borrowed_living_costs: float = 0.0
    taxes: float = 0.0
    net_cashflow: float = 0.0
    depot_subsidy: float = 0.0
    uninvested_income: float = 0.0
    insurance: float = 0.0
    month_plans: dict[int, _MonthPlan] = field(default_factory=dict)
    years: dict[int, tuple[Person, YearCharges]] = field(default_factory=dict)
    # One-time payments as (age in months, amount), for their contributions.
    bav_lump_sums: list[tuple[int, float]] = field(default_factory=list)
    depot_lump_sums: list[tuple[int, float]] = field(default_factory=list)
    capital_income: float = 0.0
    last_capital_income: float = 0.0
    unplaced: list[OneTimePayment] = field(default_factory=list)
    payments: list[tuple[int, OneTimePayment]] = field(default_factory=list)
    flows: MonthFlows = field(default_factory=MonthFlows)
    records_flows: bool = False


def _build_depot_plan(
    metadata: ForecastMetadata,
    assets_list: list[Asset],
    *,
    has_credit_target: bool,
) -> _DepotPlan | None:
    """Resolve the active Altersvorsorgedepot, if any.

    Args:
        metadata: Derived timeline boundaries.
        assets_list: All assets of the run.
        has_credit_target: Whether an ETF or regular Cash asset can receive
            money leaving the depot.

    Returns:
        The depot plan, or ``None`` without an active depot.

    Raises:
        ValueError: If there are several active depots, nowhere to credit
            their money, or a payout plan that has already ended.
    """
    depots = [
        (index, asset)
        for index, asset in enumerate(assets_list)
        if asset.asset_type == AssetType.ALTERSVORSORGEDEPOT and asset.active
    ]
    if not depots:
        return None
    if len(depots) > 1:
        raise ValueError(
            "Only one active Altersvorsorgedepot is supported, because the "
            "subsidy is granted per person; combine them into one"
        )
    index, asset = depots[0]
    # One-time payments, surplus payouts and tax refunds all need a home.
    # Without one the money would vanish, so the plan is refused up front.
    if not has_credit_target:
        raise ValueError(
            "An Altersvorsorgedepot requires at least one active ETF or Cash "
            "asset (not a Notgroschen) to receive its payouts"
        )
    start_age = metadata.start_age_months
    payout_end = asset.avd_payout_end_age * 12
    # The first simulated payout falls one month after the forecast start, so
    # a plan ending then would never pay out and lock the money forever.
    if payout_end <= start_age + 1:
        raise ValueError(
            f"Asset '{asset.name}' payout plan must end at least two months "
            "after the current age"
        )
    planned_start = asset.avd_payout_start_age * 12
    takes_lump_sum = (
        DepotPayoutOption(asset.avd_payout_option)
        == DepotPayoutOption.LUMP_SUM
        and planned_start >= start_age
    )
    return _DepotPlan(
        index=index,
        asset=asset,
        contribution_stop=contribution_stop(
            asset, metadata.retirement_age_months
        ),
        # Month 0 is only the seeded state, so nothing can be paid out there.
        payout_start=max(planned_start, start_age + 1),
        payout_end=payout_end,
        lump_sum_ratio=asset.avd_lump_sum_ratio if takes_lump_sum else 0.0,
    )


def _build_bav_plans(
    metadata: ForecastMetadata, assets_list: list[Asset]
) -> list[_BavPlan]:
    """Resolve the payout of every active bAV.

    A payout that is already due begins in the first simulated month. If its
    end age has passed as well, no month is left for a monthly payout, so the
    whole balance is paid out at once instead of staying locked forever.
    """
    plans = []
    for index, asset in enumerate(assets_list):
        if asset.asset_type != AssetType.BAV or not asset.active:
            continue
        planned_start = asset.bav_retirement_age * 12
        # Month 0 is only the seeded state, so nothing can be paid out there.
        start = max(planned_start, metadata.start_age_months + 1)
        end = asset.bav_payout_end_age * 12
        kind = BAVStrategy(asset.bav_strategy)
        if kind == BAVStrategy.LUMP_SUM or end <= start:
            kind, end = BAVStrategy.LUMP_SUM, start + 1
        plans.append(
            _BavPlan(
                index=index,
                contribution_stop=min(
                    planned_start, metadata.retirement_age_months
                ),
                payout_start=start,
                payout_end=end,
                kind=kind,
            )
        )
    return plans


def _part_time_incomes(
    metadata: ForecastMetadata,
    assets_list: list[Asset],
    *,
    has_credit_target: bool,
) -> list[Asset]:
    """Return the active part-time incomes that pay within the plan.

    Args:
        metadata: Derived timeline boundaries.
        assets_list: All assets of the run.
        has_credit_target: Whether an ETF or regular Cash asset can receive
            the income that the living costs leave over.

    Returns:
        The part-time incomes with at least one payment.

    Raises:
        ValueError: If there is such an income but no asset to receive it.
    """
    # Month 0 is only the seeded state, so the first payment comes after it.
    first_month = metadata.start_age_months + 1
    incomes = [
        asset
        for asset in assets_list
        if asset.asset_type == AssetType.PART_TIME_INCOME
        and asset.active
        and asset.job_gross_monthly_income > 0
        and asset.job_end_age * 12 > first_month
        and asset.job_start_age * 12 <= metadata.end_age_months
    ]
    # Without a home for the surplus the money would vanish, so the plan is
    # refused up front, as for an Altersvorsorgedepot.
    if incomes and not has_credit_target:
        raise ValueError(
            "A part-time income requires at least one active ETF or Cash "
            "asset (not a Notgroschen) to receive what is left over"
        )
    return incomes


def _build_engine_params(
    profile: UserProfile,
    metadata: ForecastMetadata,
    assets_list: list[Asset],
    withdrawal: WithdrawalPlan,
    config: FinevConfig,
) -> _EngineParams:
    """Build the immutable per-run context and validate cross-asset rules.

    Raises:
        ValueError: If a part-time income lacks a required ETF or Cash
            target, or the Altersvorsorgedepot cannot be run (see
            :func:`_build_depot_plan`).
    """
    # Only consider active assets for allocation targets.
    etf_indices = [
        index
        for index, asset in enumerate(assets_list)
        if asset.asset_type == AssetType.ETF and asset.active
    ]
    # A Notgroschen is left out of the Cash target pool: a bAV payout,
    # pension income or inheritance proceeds below its buffer amount could not
    # be withdrawn again. Only contributions and refills pay into it.
    cash_indices = [
        index
        for index, asset in enumerate(assets_list)
        if asset.asset_type == AssetType.CASH
        and asset.active
        and not asset.notgroschen
    ]
    inheritances = [
        asset
        for asset in assets_list
        if asset.asset_type == AssetType.INHERITANCE
        and asset.active
        and asset.inheritance_gross_amount > 0
    ]
    vbl_assets = [
        asset
        for asset in assets_list
        if asset.asset_type == AssetType.VBL_KLASSIK and asset.active
    ]
    notgroschen_indices = [
        (index, asset)
        for index, asset in enumerate(assets_list)
        if asset.asset_type == AssetType.CASH
        and asset.active
        and asset.notgroschen
    ]
    investment_plans = [
        _InvestmentPlan(
            index=index,
            asset=asset,
            monthly_interest_rate=annual_to_monthly_rate(
                asset.investment_interest_rate
            ),
        )
        for index, asset in enumerate(assets_list)
        if asset.asset_type == AssetType.INVESTMENT
        and asset.active
        and asset.investment_amount > 0
    ]
    # Pre-retirement state pension is invested in the asset with the highest
    # annual gain rate: an ETF if any exist, otherwise a Cash asset. Ties resolve
    # to the lowest index. This target is fixed for the whole run.
    pension_target_pool = etf_indices or cash_indices
    pension_target_index = (
        max(
            pension_target_pool,
            key=lambda index: assets_list[index].effective_annual_gain_rate(),
        )
        if pension_target_pool
        else None
    )

    monthly_rates = [
        annual_to_monthly_rate(asset.effective_annual_gain_rate())
        for asset in assets_list
    ]
    return _EngineParams(
        profile=profile,
        metadata=metadata,
        withdrawal=withdrawal,
        config=config,
        assets_list=assets_list,
        monthly_rates=monthly_rates,
        etf_indices=etf_indices,
        cash_indices=cash_indices,
        pension_target_index=pension_target_index,
        inheritances=inheritances,
        vbl_assets=vbl_assets,
        part_time_incomes=_part_time_incomes(
            metadata,
            assets_list,
            has_credit_target=bool(etf_indices or cash_indices),
        ),
        notgroschen_indices=notgroschen_indices,
        interest_indices=[
            *cash_indices,
            *(index for index, _ in notgroschen_indices),
        ],
        investment_plans=investment_plans,
        depot=_build_depot_plan(
            metadata,
            assets_list,
            has_credit_target=bool(etf_indices or cash_indices),
        ),
        bav_plans=_build_bav_plans(metadata, assets_list),
        capital_gains_tax_rate=config.capital_gains_tax_rate,
        etf_taxable_share=config.etf.taxable_share,
        savers_allowance=config.etf.steuerfreibetrag_euro,
        debt_monthly_rate=annual_to_monthly_rate(profile.debt_interest_rate),
        insolvency_floor=config.insolvency.schwelle_euro,
        pension_tax_free=_monthly_pension_tax_free(
            profile, metadata, withdrawal.state_pension, config
        ),
        relief_year=_calendar_year(
            profile, metadata, config.est.altersentlastung_ab_alter * 12
        )
        + 1,
    )


def _calendar_year(
    profile: UserProfile, metadata: ForecastMetadata, age_months: int
) -> int:
    """Return the calendar year of an age, counted from the start year.

    Every full year since the forecast start is one more calendar year. The
    month of the start is unknown, so the result can be one year too early.
    """
    return profile.start_year + (age_months - metadata.start_age_months) // 12


def _monthly_pension_tax_free(
    profile: UserProfile,
    metadata: ForecastMetadata,
    state_pension: StatePension | None,
    config: FinevConfig,
) -> float:
    """Return the tax-free part of a month of state pension.

    It is fixed from the first twelve months of the pension. For a pension
    that already runs, they are calculated back with its adjustment rate.
    """
    if state_pension is None:
        return 0.0
    start = state_pension.start_age * 12
    first_year = sum(
        _state_pension_for_month(metadata, state_pension, month, config)
        for month in range(start, start + 12)
    )
    year = _calendar_year(profile, metadata, start)
    return state_pension_tax_free(first_year, year, config) / 12


def _initial_state(
    params: _EngineParams,
) -> _MonthlyState:
    """Build the starting balances and cost bases for the forecast.

    INHERITANCE assets hold no running balance; inactive assets are zeroed.
    """
    balances = [
        float(asset.current_value)
        if asset.active and asset.asset_type not in NON_BALANCE_ASSET_TYPES
        else 0.0
        for asset in params.assets_list
    ]
    cost_bases = [
        float(asset.effective_cost_basis())
        if asset.active and asset.asset_type not in NON_BALANCE_ASSET_TYPES
        else 0.0
        for asset in params.assets_list
    ]
    return _MonthlyState(
        balances=balances,
        cost_bases=cost_bases,
        remaining_allowance=params.savers_allowance,
        depot_ledger=(
            DepotLedger.open_for(params.depot.asset)
            if params.depot is not None
            else DepotLedger(bonus_open=False)
        ),
    )


def _credit_to_portfolio(
    params: _EngineParams, state: _MonthlyState, amount: float
) -> tuple[float, float]:
    """Hand money to the user: repay debt first, then invest the rest.

    The rest goes to the ETF assets by balance weight, or to Cash when there
    is no ETF, increasing both balance and cost basis.

    Returns:
        The part that repaid debt and the part that was invested. They are
        less than ``amount`` only without an ETF or regular Cash asset.
    """
    repaid = min(state.debt, amount)
    state.debt -= repaid
    amount -= repaid
    targets = params.etf_indices or params.cash_indices
    if not targets:
        return repaid, 0.0
    for target_idx, allocation in _allocate_amount(
        amount, targets, state.balances
    ):
        state.balances[target_idx] += allocation
        state.cost_bases[target_idx] += allocation
    return repaid, amount


def _credit_one_time(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
    payment: OneTimePayment,
) -> None:
    """Credit a one-time payment after its tax and book what it is used for.

    It does not pay the need of its month. Only what no asset can receive
    waits for :func:`_apply_income` (``docs/specs/withdrawals.md``).
    """
    state.taxes += payment.tax
    net = payment.gross - payment.tax
    payment.repaid, invested = _credit_to_portfolio(params, state, net)
    if params.etf_indices:
        payment.to_etf = invested
    else:
        payment.to_cash = invested
    state.flows.one_time_credited += payment.repaid + invested
    payment.uninvested = net - payment.repaid - invested
    if payment.uninvested > 0:
        state.unplaced.append(payment)
    if state.records_flows:
        state.payments.append((age_months, payment))


def _receive_inheritances(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> None:
    """Tax the inheritances due this month and credit their net proceeds."""
    for asset in params.inheritances:
        if age_months != asset.inheritance_age * 12:
            continue
        gross = asset.inheritance_gross_amount
        tax = params.config.inheritance_tax.compute_tax(
            gross, asset.inheritance_relationship
        )
        state.flows.tax_on_inheritance += tax
        state.flows.income_received += gross - tax
        state.net_cashflow += gross - tax
        _credit_one_time(
            params,
            state,
            age_months,
            OneTimePayment(asset.name, "inheritance", gross, tax),
        )


def _apply_contributions(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> None:
    """Add monthly contributions to each active, non-inheritance asset.

    Each contribution is adapted for the completed forecast years so far (see
    :meth:`~finev.models.Asset.monthly_contribution_at`), so a user-defined
    annual adaption steps the payment up or down at every anniversary of the
    forecast start. This step only runs pre-retirement, and the adapted
    amount is floored at zero, so a paying-in asset can never pay out here.
    An Altersvorsorgedepot takes no more than its legal yearly maximum and
    nothing once its payout has begun. Its adaption steps with the
    contribution year, so that one year never mixes two amounts. A bAV takes
    nothing from its payout start on either.
    """
    months_run = age_months - params.metadata.start_age_months
    years_elapsed = months_run // 12
    contributions = [
        asset.monthly_contribution_at(years_elapsed)
        if asset.active and asset.asset_type not in NON_BALANCE_ASSET_TYPES
        else 0.0
        for asset in params.assets_list
    ]
    depot = params.depot
    if depot is not None:
        contributions[depot.index] = (
            state.depot_ledger.accept(
                depot.asset.monthly_contribution_at(
                    contribution_year(months_run)
                ),
                state.balances[depot.index],
                params.config.avd,
            )
            if age_months < depot.contribution_stop
            else 0.0
        )
    for plan in params.bav_plans:
        if age_months >= plan.contribution_stop:
            contributions[plan.index] = 0.0
    state.balances = [
        balance + contribution
        for balance, contribution in zip(
            state.balances, contributions, strict=True
        )
    ]
    state.cost_bases = [
        cost_basis + contribution
        for cost_basis, contribution in zip(
            state.cost_bases, contributions, strict=True
        )
    ]
    paid_in = float(sum(contributions))
    state.net_cashflow += paid_in
    state.flows.contributions += paid_in


def _inflation_multiplier(params: _EngineParams, age_months: int) -> float:
    """Return the price level of a month relative to the forecast start."""
    return _compound_growth_multiplier(
        params.profile.average_inflation_rate,
        age_months - params.metadata.start_age_months,
    )


def _wages_for_month(
    params: _EngineParams, age_months: int, price_level: float
) -> tuple[float, ...]:
    """Return the gross wage of each part-time income in the given month.

    The entered amounts are in today's money, so they rise with inflation
    like the withdrawal target.
    """
    return tuple(
        asset.job_gross_monthly_income * price_level
        for asset in params.part_time_incomes
        if asset.job_start_age * 12 <= age_months < asset.job_end_age * 12
    )


def _plan_tax_year(
    params: _EngineParams, state: _MonthlyState, first_month: int
) -> None:
    """Fix the income and the charges of the tax year that starts now.

    All income of a tax year is known when it begins: the pensions and wages
    follow from the inputs, and the payouts of a bAV or a depot from their
    balance, which nothing else changes during the payout. So the tax of the
    whole year can be withheld evenly, without a payment at its end.

    Runs after the contributions and the allowances of its first month, which
    are the last ones to reach a balance before its payout.
    """
    metadata = params.metadata
    last_month = min(first_month // 12 * 12 + 11, metadata.end_age_months)
    plans = {}
    for age in range(first_month, last_month + 1):
        price_level = _inflation_multiplier(params, age)
        plans[age] = _MonthPlan(
            price_level=price_level,
            state_pension=_state_pension_for_month(
                metadata,
                params.withdrawal.state_pension,
                age,
                params.config,
            ),
            vbl_pension=_vbl_pension_for_month(
                metadata, params.vbl_assets, age
            ),
            wages=_wages_for_month(params, age, price_level),
        )
    _plan_bav_payouts(params, state, plans)
    _plan_depot_payouts(params, state, plans)
    person = _person_of_year(params, state, first_month, plans)
    months = tuple(
        _month_income(params, state, age, plan) for age, plan in plans.items()
    )
    charges = year_charges(months, person)
    for plan, tax, insurance in zip(
        plans.values(), charges.tax, charges.insurance, strict=True
    ):
        plan.income_tax = tax
        plan.insurance = insurance
    if any(plan.one_time_payouts for plan in plans.values()):
        charges = _tax_one_time_payouts(
            list(plans.values()), months, person, charges
        )
    state.month_plans = plans
    state.years[first_month // 12] = person, charges


def _tax_one_time_payouts(
    plans: list[_MonthPlan],
    months: tuple[MonthIncome, ...],
    person: Person,
    regular: YearCharges,
) -> YearCharges:
    """Let the payouts at once bear the additional tax that they cause.

    Args:
        plans: The months of the tax year, at least one with such a payout.
        months: Their income without the payouts at once. The contributions
            already count them.
        person: Circumstances of the year.
        regular: The charges on ``months``.

    Returns:
        The charges of the year with all its income.
    """

    def at_once(plan: _MonthPlan, source: str) -> float:
        return sum(
            payout.taxable
            for payout in plan.one_time_payouts
            if payout.source == source
        )

    charges = year_charges(
        tuple(
            replace(
                month,
                occupational=month.occupational + at_once(plan, "bav_payout"),
                depot_taxable=month.depot_taxable
                + at_once(plan, "depot_payout"),
            )
            for plan, month in zip(plans, months, strict=True)
        ),
        person,
    )
    additional = sum(charges.tax) - sum(regular.tax)
    payouts = [payout for plan in plans for payout in plan.one_time_payouts]
    taxable = sum(payout.taxable for payout in payouts)
    if taxable > 0:
        for payout in payouts:
            payout.tax = additional * payout.taxable / taxable
    return charges


def _plan_bav_payouts(
    params: _EngineParams, state: _MonthlyState, plans: dict[int, _MonthPlan]
) -> None:
    """Fix the payouts of every bAV in a tax year."""
    for bav in params.bav_plans:
        balance = state.balances[bav.index]
        for age, plan in plans.items():
            if not bav.payout_start <= age < bav.payout_end:
                continue
            state.bav_instalments[bav.index], gross = plan_instalment(
                balance,
                age,
                bav.payout_start,
                bav.payout_end,
                state.bav_instalments.get(bav.index),
            )
            if gross <= 0:
                continue
            if bav.kind == BAVStrategy.LUMP_SUM:
                plan.one_time_payouts.append(
                    _OneTimePayout(bav.index, "bav_payout", gross, gross)
                )
                state.bav_lump_sums.append((age, gross))
            else:
                plan.bav_payouts[bav.index] = gross
            # The balance changes as in the monthly steps.
            balance = (balance - gross) * (1 + params.monthly_rates[bav.index])


def _plan_depot_payouts(
    params: _EngineParams, state: _MonthlyState, plans: dict[int, _MonthPlan]
) -> None:
    """Fix the payouts of the Altersvorsorgedepot in a tax year.

    The optional one-time payment comes at the payout start. The monthly
    instalment is fixed then and reviewed every twelve months; the last one
    pays out whatever is left, so the plan ends at zero.
    """
    depot = params.depot
    if depot is None:
        return
    ledger = state.depot_ledger
    balance = state.balances[depot.index]
    for age, plan in plans.items():
        if not depot.payout_start <= age < depot.payout_end:
            continue
        # The forecast start stands in for the signing date, which is unknown.
        contract_years = (age - params.metadata.start_age_months) / 12
        lump_sum = 0.0
        if age == depot.payout_start:
            lump_sum = balance * depot.lump_sum_ratio
        if lump_sum > 0:
            taxable = ledger.taxable_part(
                lump_sum, balance, contract_years, params.config.avd
            )
            plan.one_time_payouts.append(
                _OneTimePayout(depot.index, "depot_payout", lump_sum, taxable)
            )
            state.depot_lump_sums.append((age, lump_sum))
            balance -= lump_sum
        ledger.instalment, gross = plan_instalment(
            balance,
            age,
            depot.payout_start,
            depot.payout_end,
            ledger.instalment,
        )
        if gross > 0:
            plan.depot_payout = gross
            plan.depot_taxable = ledger.taxable_part(
                gross, balance, contract_years, params.config.avd
            )
            balance -= gross
        balance *= 1 + params.monthly_rates[depot.index]


def _person_of_year(
    params: _EngineParams,
    state: _MonthlyState,
    first_month: int,
    plans: dict[int, _MonthPlan],
) -> Person:
    """Return the circumstances of the tax year that starts now."""
    profile, metadata = params.profile, params.metadata
    pension = params.withdrawal.state_pension
    age = first_month // 12
    retired = first_month >= metadata.retirement_age_months
    salary = 0.0
    if pension is not None and not retired:
        salary = pension.annual_income * (1 + pension.salary_growth_rate) ** (
            age - metadata.start_age_months // 12
        )
    partner_income = 0.0
    if profile.filing_status == FilingStatus.MARRIED:
        price_level = sum(plan.price_level for plan in plans.values()) / len(
            plans
        )
        partner_income = profile.partner_income * price_level
    return Person(
        config=params.config,
        retired=retired,
        salary=salary,
        status=FilingStatus(profile.filing_status),
        partner_income=partner_income,
        childless=profile.childless,
        full_pensioner=age >= FULL_PENSION_AGE
        and plans[first_month].state_pension > 0,
        relief_year=(
            params.relief_year
            if age > params.config.est.altersentlastung_ab_alter
            else None
        ),
        # Only voluntary members pay on it.
        capital_income=(
            state.last_capital_income
            if retired and plans[first_month].state_pension <= 0
            else 0.0
        ),
    )


def first_year_tax_saving(
    profile: UserProfile, state_pension: StatePension | None
) -> TaxSaving:
    """Return what a deduction saves in the first year of a forecast.

    It is based on the salary and the income of the partner only, without
    any other income of that year. The forecast itself counts everything.

    Args:
        profile: User profile.
        state_pension: State pension with the salary, if there is one.

    Returns:
        A function from the deduction to the income tax it saves.
    """
    config = get_config()
    # The first payment comes one month after the forecast start.
    first_month = profile.current_age_years * 12 + profile.current_age_months
    first_month += 1
    retired = profile.retirement_age * 12 <= first_month
    salary = 0.0
    if state_pension is not None and not retired:
        salary = state_pension.annual_income
    person = Person(
        config=config,
        retired=retired,
        salary=salary,
        status=FilingStatus(profile.filing_status),
        partner_income=(
            profile.partner_income
            if profile.filing_status == FilingStatus.MARRIED
            else 0.0
        ),
        childless=profile.childless,
    )
    return year_charges((MonthIncome(),), person).saving(person)


def _month_income(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
    plan: _MonthPlan,
) -> MonthIncome:
    """Return the income of a month as the tax and the insurance see it.

    A payout at once is only in the bases of the contributions. Its tax is
    added by :func:`_tax_one_time_payouts`.
    """
    base = MonthIncome(
        index=plan.price_level,
        state_pension=plan.state_pension,
        state_pension_tax_free=(
            params.pension_tax_free if plan.state_pension > 0 else 0.0
        ),
        occupational=plan.vbl_pension,
        occupational_base=plan.vbl_pension,
    )
    if not (plan.wages or params.bav_plans or params.depot):
        return base
    wage, mini_jobs = split_jobs(
        plan.wages, plan.price_level, params.config.sv
    )
    bav = sum(plan.bav_payouts.values())
    return replace(
        base,
        occupational=plan.vbl_pension + bav,
        occupational_base=plan.vbl_pension
        + _contribution_base(params, state.bav_lump_sums, age_months, bav),
        wage=wage,
        mini_jobs=mini_jobs,
        depot_taxable=plan.depot_taxable,
        depot_base=_contribution_base(
            params, state.depot_lump_sums, age_months, plan.depot_payout
        ),
    )


def _contribution_base(
    params: _EngineParams,
    lump_sums: list[tuple[int, float]],
    age_months: int,
    payout: float,
) -> float:
    """Return what the payouts of a month count for in the insurance.

    A one-time payment does not count in its own month, but with 1/120 in
    each of the following 120 months (§ 229 Abs. 1 Satz 3 SGB V).

    Args:
        params: Immutable per-run context.
        lump_sums: The one-time payments so far as (age in months, amount).
        age_months: Age in months for the current forecast month.
        payout: The monthly payouts of the month.
    """
    spread = params.config.sv.kapitalleistung_monate
    for paid_at, amount in lump_sums:
        if paid_at < age_months <= paid_at + spread:
            payout += amount / spread
    return payout


def _pays_into_depot_in_retirement(
    params: _EngineParams, age_months: int
) -> bool:
    """Return whether a depot contribution is due in a retirement month."""
    return (
        params.depot is not None
        and params.metadata.retirement_age_months
        <= age_months
        < params.depot.contribution_stop
    )


def _apply_retirement_depot_contribution(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> None:
    """Move this month's depot contribution out of the Cash and ETF assets.

    Runs after the month's living costs, purchases and loan payments, so it
    only ever uses what they leave over. The contribution is voluntary: it is
    skipped while there is debt and shrinks to what the Cash and a taxed sale
    of all ETF assets bring, so it never causes borrowing.
    """
    depot = params.depot
    if depot is None or state.debt > 0:
        return
    months_run = age_months - params.metadata.start_age_months
    planned = state.depot_ledger.acceptable(
        depot.asset.monthly_contribution_at(contribution_year(months_run)),
        params.config.avd,
    )
    raised = _move_out_of_etf_and_cash(params, state, planned, age_months)
    balance = state.balances[depot.index]
    state.depot_ledger.accept(raised, balance, params.config.avd)
    state.balances[depot.index] = balance + raised
    state.cost_bases[depot.index] += raised


def _settle_depot_year(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> None:
    """Credit the state support when a depot contribution year ends.

    A contribution year is a block of twelve monthly payments counted from the
    forecast start; the last one ends early when the contributions stop. The
    allowances go into the depot, the tax refund to the person.
    """
    depot = params.depot
    if depot is None or state.depot_ledger.year_contributions <= 0:
        return
    months_run = age_months - params.metadata.start_age_months
    if months_run % 12 != 0 and age_months != depot.contribution_stop:
        return
    year_start_age = (
        params.metadata.start_age_months + contribution_year(months_run) * 12
    )
    # The refund belongs to the tax year of the first payment.
    person, charges = state.years[(year_start_age + 1) // 12]
    subsidy = state.depot_ledger.settle_year(
        depot.asset,
        state.balances[depot.index],
        year_start_age,
        charges.saving(person),
        params.config.avd,
    )
    state.balances[depot.index] += subsidy.paid_into_depot
    state.cost_bases[depot.index] += subsidy.paid_into_depot
    _credit_to_portfolio(params, state, subsidy.tax_refund)
    credited = subsidy.paid_into_depot + subsidy.tax_refund
    state.depot_subsidy += credited
    state.flows.depot_subsidy += credited


def _take_payout(state: _MonthlyState, index: int, gross: float) -> None:
    """Take a gross payout out of the balance of a bAV or a depot."""
    balance = state.balances[index]
    state.balances[index] = balance - gross
    state.cost_bases[index] *= 1 - gross / balance
    state.flows.payout_received += gross


def _apply_one_time_payouts(
    params: _EngineParams, state: _MonthlyState, age_months: int
) -> None:
    """Take the payouts at once out of their balances and credit them."""
    for payout in state.month_plans[age_months].one_time_payouts:
        _take_payout(state, payout.index, payout.gross)
        state.flows.one_time_tax += payout.tax
        name = params.assets_list[payout.index].name
        _credit_one_time(
            params,
            state,
            age_months,
            OneTimePayment(name, payout.source, payout.gross, payout.tax),
        )


def _apply_depot_payout(
    params: _EngineParams, state: _MonthlyState, age_months: int
) -> float:
    """Take the instalment of the month out of the Altersvorsorgedepot.

    Returns:
        The gross payout of the month, which the caller must pass on.
    """
    gross = state.month_plans[age_months].depot_payout
    if params.depot is not None and gross > 0:
        _take_payout(state, params.depot.index, gross)
    return gross


def _apply_bav_payout(
    params: _EngineParams, state: _MonthlyState, age_months: int
) -> float:
    """Take the instalment of the month out of every bAV that pays monthly.

    Returns:
        The gross payout, which the caller must pass on.
    """
    payouts = state.month_plans[age_months].bav_payouts
    for index, gross in payouts.items():
        _take_payout(state, index, gross)
    return sum(payouts.values())


def _apply_charges(state: _MonthlyState, age_months: int) -> float:
    """Book the income tax and the insurance on the regular income of a month.

    Returns:
        Their sum, which the caller must pay from the income or the assets.
    """
    plan = state.month_plans[age_months]
    state.taxes += plan.income_tax
    state.insurance += plan.insurance
    state.flows.income_tax += plan.income_tax
    state.flows.social_insurance += plan.insurance
    return plan.income_tax + plan.insurance


def _buffer_amount(
    params: _EngineParams, asset: Asset, age_months: int
) -> float:
    """Return the protected amount of a Notgroschen in a month.

    With the inflation adaption switched on, the entered amount is in today's
    money and grows from the forecast start.
    """
    if not asset.notgroschen_keep_inflation:
        return asset.notgroschen_target
    return asset.notgroschen_target * _compound_growth_multiplier(
        asset.notgroschen_inflation_rate,
        age_months - params.metadata.start_age_months,
    )


def _available_balance(
    params: _EngineParams, state: _MonthlyState, index: int, age_months: int
) -> float:
    """Return how much of an asset a draw may take in this month.

    That is the whole balance, except for a Notgroschen
    (``docs/specs/notgroschen.md``): only what it holds above its buffer
    amount is available. A need the rest could have covered is borrowed
    instead.
    """
    asset = params.assets_list[index]
    balance = state.balances[index]
    if not asset.notgroschen:
        return balance
    return max(balance - _buffer_amount(params, asset, age_months), 0.0)


def _withdrawable_balances(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> dict[int, float]:
    """Return what a draw may take from each withdrawable asset, by index.

    Only ETFs and Cash are withdrawable. A bAV and an Altersvorsorgedepot pay
    out by their own plan only. For a Notgroschen see
    :func:`_available_balance`.
    """
    return {
        i: _available_balance(params, state, i, age_months)
        for i, asset in enumerate(params.assets_list)
        if asset.active and asset.asset_type in (AssetType.ETF, AssetType.CASH)
    }


def _gross_up_withdrawal(
    params: _EngineParams,
    state: _MonthlyState,
    sources: dict[int, float],
    withdrawal_target: float,
) -> float:
    """Return the gross ETF sale that nets ``withdrawal_target`` after tax.

    The net target must be grossed up to cover ETF capital-gains tax on the
    taxable gains portion of the withdrawal, accounting for any remaining annual
    tax-free allowance. ``sources`` holds the available balance of each ETF
    to sell by its index.
    """
    total_balance = float(sum(sources.values()))
    taxable_gains_ratio = 0.0
    # Only ETFs with positive gains contribute taxable gains.
    for i, available in sources.items():
        balance = state.balances[i]
        cost_basis = state.cost_bases[i]
        if balance <= 0:
            continue
        gains = balance - cost_basis
        if gains <= 0:
            continue
        gains_ratio = gains / balance
        taxable_gains_ratio += (
            (available / total_balance)
            * gains_ratio
            * params.etf_taxable_share
        )

    gross_target = withdrawal_target
    if taxable_gains_ratio > 0 and params.capital_gains_tax_rate > 0:
        if state.remaining_allowance > 0:
            allowance_threshold = (
                state.remaining_allowance / taxable_gains_ratio
            )
            if withdrawal_target > allowance_threshold:
                numerator = withdrawal_target - (
                    params.capital_gains_tax_rate * state.remaining_allowance
                )
                denominator = (
                    1 - params.capital_gains_tax_rate * taxable_gains_ratio
                )
                gross_target = (
                    numerator / denominator
                    if denominator > 0
                    else total_balance
                )
        else:
            denominator = (
                1 - params.capital_gains_tax_rate * taxable_gains_ratio
            )
            gross_target = (
                withdrawal_target / denominator
                if denominator > 0
                else total_balance
            )
    return gross_target


def _apply_income(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
    *,
    bav_payout: float,
    depot_payout: float,
) -> None:
    """Pay the need of the month from its income, then from the assets.

    The need is the income tax and the insurance of the month and, in
    retirement, the withdrawal that the user has left after them. The gross
    income pays for it in the order of ``docs/specs/withdrawals.md``, then the
    part of a one-time payment that no asset could receive. What is
    left over is credited to the portfolio; whatever remains open is drawn
    from the withdrawable assets by :func:`_draw_from_assets`.

    ``net_cashflow`` gets the income from outside less the withdrawal and
    less what no asset can receive. The tax and the insurance are in columns
    of their own.

    Args:
        params: Immutable per-run context.
        state: Mutable monthly state.
        age_months: Age in months for the current forecast month.
        bav_payout: Gross instalments of all bAVs this month.
        depot_payout: Gross instalment of an Altersvorsorgedepot this month.
    """
    plan = state.month_plans[age_months]
    retired = age_months >= params.metadata.retirement_age_months
    target = (
        float(params.withdrawal.monthly_withdrawal) * plan.price_level
        if retired
        else 0.0
    )
    wages = sum(plan.wages)
    earned = plan.state_pension + plan.vbl_pension + wages
    state.flows.income_received += earned
    state.flows.gross_income = earned + bav_payout + depot_payout

    need = target + _apply_charges(state, age_months)
    unplaced, state.unplaced = state.unplaced, []
    if need == 0 and earned + bav_payout + depot_payout == 0 and not unplaced:
        return
    amounts = (
        plan.state_pension,
        plan.vbl_pension,
        bav_payout,
        wages,
        depot_payout,
    )
    used = _spend_in_order(need, amounts)
    left = [
        amount - spent for amount, spent in zip(amounts, used, strict=True)
    ]
    payout_left = left[2] + left[4]
    earned_left = sum(left) - payout_left
    cashflow_before = state.net_cashflow
    repaid = invested = 0.0
    if not retired and params.pension_target_index is not None:
        # Pensions and wages next to a salary go to a single asset.
        state.balances[params.pension_target_index] += earned_left
        state.cost_bases[params.pension_target_index] += earned_left
        invested, earned_left = earned_left, 0.0
    surplus = earned_left + payout_left
    uninvested = 0.0
    if surplus > 0:
        repaid, credited = _credit_to_portfolio(params, state, surplus)
        invested += credited
        uninvested = surplus - repaid - credited
    still_open = need - sum(used)
    for payment in unplaced:
        payment.living_costs = min(payment.uninvested, max(still_open, 0.0))
        payment.uninvested -= payment.living_costs
        still_open -= payment.living_costs
        state.flows.one_time_uninvested += payment.uninvested
        uninvested += payment.uninvested
    state.uninvested_income += uninvested
    balances_before, taxes_before = state.balances, state.taxes
    borrowed = (
        _draw_from_assets(params, state, still_open, age_months)
        if still_open > 0
        else 0.0
    )
    if retired:
        state.borrowed_living_costs += borrowed
    # A sale books its proceeds as spent, but part of them only pays the tax
    # and the insurance, so the cashflow of the month is set as a whole.
    state.net_cashflow = cashflow_before + earned - target - uninvested
    if not state.records_flows:
        return

    flows = state.flows
    flows.target = target
    (
        flows.state_pension,
        flows.vbl_pension,
        flows.bav_payout,
        flows.part_time_income,
        flows.depot_payout,
    ) = used
    for payment in unplaced:
        # A depot is refused without an asset that can receive its money.
        if payment.source == "inheritance":
            flows.inheritance += payment.living_costs
        else:
            flows.bav_payout += payment.living_costs
    flows.surplus_repaid += repaid
    flows.surplus_invested += invested
    flows.borrowed = borrowed
    flows.sale_tax = state.taxes - taxes_before
    # A sale replaces the list of balances, so the old one is still intact.
    drawn = {AssetType.ETF: 0.0, AssetType.CASH: 0.0}
    for asset, before, after in zip(
        params.assets_list, balances_before, state.balances, strict=True
    ):
        if before != after:
            drawn[asset.asset_type] += before - after
    flows.from_etf = drawn[AssetType.ETF]
    flows.from_cash = drawn[AssetType.CASH]


def _spend_in_order(need: float, amounts: Iterable[float]) -> list[float]:
    """Return how much of each amount a need uses, one after the other."""
    used = []
    for amount in amounts:
        used.append(min(amount, need))
        need -= used[-1]
    return used


def _apply_investments(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> None:
    """Pay for planned purchases due this month and service their loans.

    A one-time investment is drawn from the assets in full in its purchase
    month. A long-term (financed) investment takes on a loan of the purchase
    price in that month; from the next month on, the outstanding balance
    accrues interest and the fixed monthly payment is drawn from the assets
    until the loan is repaid. Both run in pre- and post-retirement months alike
    (see :func:`_draw_from_assets` for how the money is raised).
    """
    for plan in params.investment_plans:
        start_months = plan.asset.investment_age * 12
        if age_months < start_months:
            continue
        if plan.asset.investment_kind == InvestmentKind.ONE_TIME:
            if age_months == start_months:
                state.flows.purchases += plan.asset.investment_amount
                _draw_from_assets(
                    params, state, plan.asset.investment_amount, age_months
                )
            continue
        if age_months == start_months:
            # The loan is drawn to pay the seller: no money passes through the
            # portfolio, only the liability appears.
            state.loan_balances[plan.index] = float(
                plan.asset.investment_amount
            )
            state.flows.purchases += plan.asset.investment_amount
            continue
        outstanding = state.loan_balances.get(plan.index, 0.0)
        if outstanding <= 0:
            continue
        state.flows.loan_interest += outstanding * plan.monthly_interest_rate
        outstanding *= 1 + plan.monthly_interest_rate
        payment = min(plan.asset.investment_monthly_payment, outstanding)
        state.loan_balances[plan.index] = outstanding - payment
        _draw_from_assets(params, state, payment, age_months)


def _draw_from_assets(
    params: _EngineParams,
    state: _MonthlyState,
    net_target: float,
    age_months: int,
) -> float:
    """Fund a net cash need from the withdrawable assets, after tax.

    Sells assets (see :func:`_sell_assets`) and borrows any remainder they
    could not cover. Used both for the post-retirement withdrawal
    (``docs/specs/withdrawals.md``) and for investment purchases and loan
    payments (``docs/specs/investments.md``), which can also fall in
    pre-retirement months.

    Args:
        params: Immutable per-run context.
        state: Mutable monthly state (balances, cost bases, debt, tax counters).
        net_target: The net amount that must actually be paid out, > 0.
        age_months: Age in months for the current forecast month.

    Returns:
        The borrowed amount; zero if the assets cover the need.
    """
    net_from_assets = _sell_assets(
        params,
        state,
        net_target,
        _withdrawable_balances(params, state, age_months),
    )
    # The shortfall becomes debt: total wealth is allowed to go negative.
    shortfall = net_target - net_from_assets
    if shortfall > 0:
        state.debt += shortfall
        state.net_cashflow -= shortfall
        return shortfall
    return 0.0


def _sell_assets(
    params: _EngineParams,
    state: _MonthlyState,
    net_target: float,
    sources: dict[int, float],
) -> float:
    """Raise a net amount from the given assets, after tax.

    The single place where money leaves the portfolio, and the one that puts
    Cash before the ETFs (``docs/specs/withdrawals.md``): Cash pays as far as
    it goes, and only the rest is grossed up for the ETF capital-gains tax and
    sold. Several assets of one type share by available balance. The cost
    bases shrink with the balances.

    Args:
        params: Immutable per-run context.
        state: Mutable monthly state (balances, cost bases, tax counters).
        net_target: The net amount wanted.
        sources: How much may be taken from each source asset, by its index.

    Returns:
        The net amount raised: the target, or less if the assets run out.
    """
    cash: dict[int, float] = {}
    etfs: dict[int, float] = {}
    for i, available in sources.items():
        is_etf = params.assets_list[i].asset_type == AssetType.ETF
        (etfs if is_etf else cash)[i] = available
    cash_total = float(sum(cash.values()))
    etf_total = float(sum(etfs.values()))
    net_from_assets = 0.0
    if cash_total + etf_total > 0:
        cash_drawn = min(net_target, cash_total)
        still_open = net_target - cash_drawn
        etf_drawn = 0.0
        if still_open > 0 and etf_total > 0:
            etf_drawn = min(
                _gross_up_withdrawal(params, state, etfs, still_open),
                etf_total,
            )
        drawn = cash_drawn + etf_drawn
        new_balances: list[float] = []
        new_cost_bases: list[float] = []
        etf_taxable_gains = 0.0
        for i, (balance, cost_basis) in enumerate(
            zip(state.balances, state.cost_bases, strict=True)
        ):
            available = sources.get(i, 0.0)
            if available <= 0:
                # Asset is not a source now; keep as is.
                new_balances.append(balance)
                new_cost_bases.append(max(cost_basis, 0.0))
                continue

            if i in etfs:
                asset_draw = etf_drawn * (available / etf_total)
            else:
                asset_draw = cash_drawn * (available / cash_total)
            draw_ratio = asset_draw / balance
            new_balance = max(balance - asset_draw, 0.0)
            cost_basis_reduction = cost_basis * draw_ratio
            new_cost_basis = max(cost_basis - cost_basis_reduction, 0.0)

            if i in etfs:
                gains = balance - cost_basis
                if gains > 0:
                    gains_portion = asset_draw * (gains / balance)
                    etf_taxable_gains += (
                        gains_portion * params.etf_taxable_share
                    )

            new_balances.append(new_balance)
            new_cost_bases.append(new_cost_basis)

        state.balances = new_balances
        state.cost_bases = new_cost_bases
        allowance_used = min(state.remaining_allowance, etf_taxable_gains)
        taxable_after_allowance = etf_taxable_gains - allowance_used
        draw_taxes = taxable_after_allowance * params.capital_gains_tax_rate
        state.remaining_allowance -= allowance_used
        state.capital_income += etf_taxable_gains
        state.taxes += draw_taxes
        net_from_assets = drawn - draw_taxes
        state.net_cashflow += -drawn + draw_taxes

    # A tiny epsilon keeps floating-point noise from counting as a shortfall
    # when the assets fully cover the target.
    if net_target - net_from_assets > 1e-9:
        return net_from_assets
    return net_target


def _move_out_of_etf_and_cash(
    params: _EngineParams,
    state: _MonthlyState,
    net_target: float,
    age_months: int,
) -> float:
    """Raise a net amount from available Cash and ETF as an internal transfer.

    The sale books its proceeds as money leaving the portfolio. The caller only
    moves them within the user's own wealth, as in a Notgroschen refill, so
    that entry is reversed here. The tax on the sale stays in ``taxes``.

    Returns:
        The net amount raised: the target, or less if the assets run out.
    """
    indices = (
        params.etf_indices
        + params.cash_indices
        + [index for index, _ in params.notgroschen_indices]
    )
    sources = {
        i: _available_balance(params, state, i, age_months) for i in indices
    }
    raised = _sell_assets(params, state, net_target, sources)
    state.net_cashflow += raised
    return raised


def _repay_debt(
    params: _EngineParams, state: _MonthlyState, age_months: int
) -> None:
    """Repay debt from earlier months out of the Cash and ETF assets.

    Goes as far as the money lasts. Borrowing already counted the spending in
    ``net_cashflow``, so the repayment is an internal transfer.
    """
    if state.debt <= 0:
        return
    raised = _move_out_of_etf_and_cash(params, state, state.debt, age_months)
    # The sale of a large amount can miss the target by a rounding error. Any
    # rest would count as debt and block this month's depot contribution.
    if math.isclose(raised, state.debt):
        state.debt = 0.0
    else:
        state.debt -= raised


def _notgroschen_refill_need(
    params: _EngineParams,
    state: _MonthlyState,
    index: int,
    asset: Asset,
    age_months: int,
) -> float:
    """Return this month's refill of a Notgroschen below its buffer amount.

    That is the gap, but at most the contribution of the last working month.
    Without a working month in the forecast it is the entered contribution.
    """
    metadata = params.metadata
    last_working_month = max(
        metadata.retirement_age_months - 1 - metadata.start_age_months, 0
    )
    gap = _buffer_amount(params, asset, age_months) - state.balances[index]
    return min(gap, asset.monthly_contribution_at(last_working_month // 12))


def _apply_notgroschen_topup(
    params: _EngineParams,
    state: _MonthlyState,
    age_months: int,
) -> None:
    """Refill each Notgroschen below its amount from the ETFs in retirement.

    The refill (:func:`_notgroschen_refill_need`) is discretionary: it is
    skipped in any month the ETFs cannot cover it after the tax on their sale,
    so it never borrows.
    """
    for index, asset in params.notgroschen_indices:
        needed = _notgroschen_refill_need(
            params, state, index, asset, age_months
        )
        if needed <= 0:
            continue
        sources = {
            i: _available_balance(params, state, i, age_months)
            for i in params.etf_indices
        }
        # ``needed`` must arrive after tax, so the sale has to be larger.
        gross = _gross_up_withdrawal(params, state, sources, needed)
        if gross > float(sum(sources.values())):
            continue
        raised = _sell_assets(params, state, needed, sources)
        # The sale books its proceeds as money leaving the portfolio, but a
        # refill only moves them between the user's own assets, so that entry
        # is reversed: net cashflow must show the month's actual spending, not
        # the internal transfer. Any tax the sale incurred stays in ``taxes``.
        state.net_cashflow += raised
        state.balances[index] += raised
        state.cost_bases[index] += raised


def _apply_growth(
    params: _EngineParams,
    state: _MonthlyState,
) -> None:
    """Compound each balance and withhold the tax on the interest of Cash.

    The booked growth is the one before tax.
    """
    interest = {
        index: earned
        for index in params.interest_indices
        if (earned := state.balances[index] * params.monthly_rates[index]) > 0
    }
    if state.records_flows:
        state.flows.growth = sum(
            balance * params.monthly_rates[i]
            for i, balance in enumerate(state.balances)
        )
    state.balances = [
        balance * (1 + params.monthly_rates[i])
        for i, balance in enumerate(state.balances)
    ]
    if interest:
        _withhold_interest_tax(params, state, interest)


def _withhold_interest_tax(
    params: _EngineParams,
    state: _MonthlyState,
    interest: dict[int, float],
) -> None:
    """Take the capital-gains tax on interest out of the Cash accounts.

    Interest is taxable in full. It uses what is left of the saver's allowance
    of the year, and every account bears the tax in proportion to its interest.

    Args:
        params: Immutable per-run context.
        state: Mutable monthly state, with the interest already credited.
        interest: The interest of each account by its index, all above zero.
    """
    total = sum(interest.values())
    state.capital_income += total
    allowance_used = min(state.remaining_allowance, total)
    state.remaining_allowance -= allowance_used
    tax = (total - allowance_used) * params.capital_gains_tax_rate
    if tax <= 0:
        return
    for index, earned in interest.items():
        state.balances[index] -= tax * earned / total
    state.taxes += tax
    state.flows.interest_tax = tax


def _apply_debt_interest(
    params: _EngineParams,
    state: _MonthlyState,
) -> None:
    """Compound any outstanding debt by the monthly debt interest rate."""
    if state.debt > 0:
        state.flows.debt_interest = state.debt * params.debt_monthly_rate
        state.debt *= 1 + params.debt_monthly_rate


def _apply_insolvency_floor(
    params: _EngineParams,
    state: _MonthlyState,
) -> None:
    """Cap debt at the Privatinsolvenz floor so total wealth cannot pass it.

    Capping the debt at ``asset_total + insolvency_floor`` floors
    ``asset_total - debt`` at ``-insolvency_floor``. Outstanding investment
    loans are deliberately left out: a serviced loan is secured borrowing
    against something the user bought, not the unsecured overdraft this floor
    models, so a reported total may sit below the floor while such a loan runs. Because the cap is applied to the carried-over state
    (not just the output), the capped debt stops compounding, so a later
    inheritance that repays it can lift the forecast back out of insolvency.
    """
    asset_total = sum(
        balance
        for asset, balance in zip(
            params.assets_list, state.balances, strict=True
        )
        if asset.asset_type not in NON_BALANCE_ASSET_TYPES
    )
    max_debt = asset_total + params.insolvency_floor
    if state.debt > max_debt:
        state.flows.debt_written_off = state.debt - max_debt
        state.debt = max_debt


def _build_row(
    params: _EngineParams,
    state: _MonthlyState,
    month_index: int,
    age_years: int,
    age_month_in_year: int,
) -> dict[str, float | int]:
    """Assemble one output row from the current state (excludes inheritance)."""
    row: dict[str, float | int] = {
        "month_index": month_index,
        "age_years": int(age_years),
        "age_months": int(age_month_in_year),
        "net_cashflow": float(state.net_cashflow),
        "taxes": float(state.taxes),
    }
    if params.depot is not None:
        row[DEPOT_SUBSIDY_COLUMN] = float(state.depot_subsidy)
    row[SOCIAL_INSURANCE_COLUMN] = float(state.insurance)
    row[UNINVESTED_INCOME_COLUMN] = float(state.uninvested_income)
    # INHERITANCE assets always hold a zero balance — exclude from columns.
    for asset, balance in zip(params.assets_list, state.balances, strict=True):
        if asset.asset_type not in NON_BALANCE_ASSET_TYPES:
            row[asset.name] = float(balance)
    # Total wealth nets outstanding debt and any unpaid investment loans
    # against the asset balances, so it may be negative once withdrawals have
    # exhausted the assets or while a financed purchase is still being repaid.
    row["total"] = float(
        sum(
            balance
            for asset, balance in zip(
                params.assets_list, state.balances, strict=True
            )
            if asset.asset_type not in NON_BALANCE_ASSET_TYPES
        )
        - state.debt
        - sum(state.loan_balances.values())
    )
    return row


def _simulate(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None,
    *,
    top_up_notgroschen: bool = True,
    records_flows: bool = False,
) -> Iterator[tuple[_EngineParams, _MonthlyState, int]]:
    """Run the monthly pipeline and hand over the state after every month.

    The monthly timeline is an ordered pipeline of per-month steps (inheritance,
    contributions, payouts, withdrawal, debt repayment, purchases, growth);
    each step is a small function operating on the shared :class:`_MonthlyState`.

    Args:
        profile: User profile values for the forecast.
        assets: Asset definitions and cashflows.
        withdrawal: Withdrawal configuration after retirement.
        top_up_notgroschen: Whether the ETFs refill a Notgroschen below its
            buffer amount in retirement.
        records_flows: Whether ``state.flows`` explains every month. The
            retirement search does without, because it runs very often.

    Yields:
        The run's context, the state, and the age in months, starting with the
        seeded state. The state is the same object each time.

    Raises:
        ValueError: If inputs are invalid.
    """
    metadata = _validate_profile(profile)
    assets_list = _validate_assets(assets)
    withdrawal = withdrawal or WithdrawalPlan()
    _validate_withdrawal(withdrawal)
    _validate_scenario(profile, assets_list, withdrawal)
    config = get_config()

    params = _build_engine_params(
        profile, metadata, assets_list, withdrawal, config
    )
    state = _initial_state(params)
    state.records_flows = records_flows

    months = metadata.end_age_months - metadata.start_age_months
    for month_index in range(months + 1):
        age_months = metadata.start_age_months + month_index
        if month_index > 0 and age_months % 12 == 0:
            state.remaining_allowance = params.savers_allowance

        state.taxes = 0.0
        state.net_cashflow = 0.0
        state.depot_subsidy = 0.0
        state.uninvested_income = 0.0
        state.insurance = 0.0
        if records_flows:
            state.flows = MonthFlows()
        if month_index > 0:
            retired = age_months >= metadata.retirement_age_months
            _receive_inheritances(params, state, age_months)
            if not retired:
                _apply_contributions(params, state, age_months)
            # A contribution paid in retirement comes last, from what the month
            # leaves over, and its year is settled after it. No payout can fall
            # in such a month, because the contributions stop before it.
            pays_in_late = _pays_into_depot_in_retirement(params, age_months)
            if not pays_in_late:
                _settle_depot_year(params, state, age_months)
            if month_index == 1 or age_months % 12 == 0:
                state.last_capital_income = state.capital_income
                state.capital_income = 0.0
                _plan_tax_year(params, state, age_months)
            _apply_one_time_payouts(params, state, age_months)
            _apply_income(
                params,
                state,
                age_months,
                bav_payout=_apply_bav_payout(params, state, age_months),
                depot_payout=_apply_depot_payout(params, state, age_months),
            )
            # Debt costs interest, so it goes before the voluntary refill. Debt
            # caused by a purchase below is repaid from the next month on.
            _repay_debt(params, state, age_months)
            if top_up_notgroschen and retired:
                _apply_notgroschen_topup(params, state, age_months)
            _apply_investments(params, state, age_months)
            if pays_in_late:
                _apply_retirement_depot_contribution(params, state, age_months)
                _settle_depot_year(params, state, age_months)
            _apply_growth(params, state)
            _apply_debt_interest(params, state)
            _apply_insolvency_floor(params, state)

        yield params, state, age_months


def forecast_wealth(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> pd.DataFrame:
    """Forecast monthly balances per asset and total.

    Args:
        profile: User profile values for the forecast.
        assets: Asset definitions and cashflows.
        withdrawal: Withdrawal configuration after retirement.

    Returns:
        DataFrame with monthly balances, net cashflow, taxes, and totals, plus
        :data:`DEPOT_SUBSIDY_COLUMN` when an Altersvorsorgedepot is active and
        :data:`UNINVESTED_INCOME_COLUMN` when income could not be invested and
        :data:`SOCIAL_INSURANCE_COLUMN` when contributions are due.

    Raises:
        ValueError: If inputs are invalid.
        OverflowError: If an input is so large that a result is not finite.
    """
    return _wealth_frame(
        [
            _build_row(
                params, state, month_index, age_months // 12, age_months % 12
            )
            for month_index, (params, state, age_months) in enumerate(
                _simulate(profile, assets, withdrawal)
            )
        ]
    )


def _wealth_frame(rows: list[dict[str, float | int]]) -> pd.DataFrame:
    """Build the forecast frame from its rows and check it."""
    forecast = pd.DataFrame(rows)
    if not forecast.map(math.isfinite).all(axis=None):
        raise OverflowError("The forecast exceeds the largest number")
    empty = [
        column
        for column in (SOCIAL_INSURANCE_COLUMN, UNINVESTED_INCOME_COLUMN)
        if forecast[column].sum() < _SMALLEST_PAYMENT
    ]
    return forecast.drop(columns=empty)


@dataclass(frozen=True)
class ExplainedForecast:
    """A forecast together with what explains it, from one simulation.

    Attributes:
        wealth: The frame that :func:`forecast_wealth` returns.
        cashflow: One row per month of ``wealth``: ``month_index``,
            ``age_years``, ``age_months``, whether the month is ``retired``,
            its ``price_level`` relative to the forecast start, the ``total``
            and ``taxes`` of ``wealth``, and the fields of
            :class:`~finev.cashflow.MonthFlows`.
        payments: One row per one-time payment in the order they arrive:
            ``age_years``, ``age_months`` and the fields of
            :class:`~finev.cashflow.OneTimePayment`.
    """

    wealth: pd.DataFrame
    cashflow: pd.DataFrame
    payments: pd.DataFrame


def explain_forecast(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
) -> ExplainedForecast:
    """Run the forecast and record where the money of each month moves.

    Args:
        profile: User profile values for the forecast.
        assets: Asset definitions and cashflows.
        withdrawal: Withdrawal configuration after retirement.

    Returns:
        The forecast of :func:`forecast_wealth`, its monthly cashflows and
        its one-time payments.

    Raises:
        ValueError: If inputs are invalid.
        OverflowError: If an input is so large that a result is not finite.
    """
    rows: list[dict[str, float | int]] = []
    cashflow: list[dict[str, float | int | bool]] = []
    for month_index, (params, state, age_months) in enumerate(
        _simulate(profile, assets, withdrawal, records_flows=True)
    ):
        row = _build_row(
            params, state, month_index, age_months // 12, age_months % 12
        )
        rows.append(row)
        cashflow.append(
            {
                "month_index": month_index,
                "age_years": age_months // 12,
                "age_months": age_months % 12,
                # Month 0 is only the seeded state: nothing is paid in it.
                "retired": month_index > 0
                and age_months >= params.metadata.retirement_age_months,
                "price_level": _inflation_multiplier(params, age_months),
                "total": row["total"],
                "taxes": row["taxes"],
                UNINVESTED_INCOME_COLUMN: row[UNINVESTED_INCOME_COLUMN],
                **asdict(state.flows),
            }
        )
    # The state is the same object in every month.
    payments = pd.DataFrame(
        [
            {
                "age_years": age_months // 12,
                "age_months": age_months % 12,
                **asdict(payment),
            }
            for age_months, payment in state.payments
        ],
        columns=[
            "age_years",
            "age_months",
            *(one.name for one in fields(OneTimePayment)),
        ],
    )
    return ExplainedForecast(
        _wealth_frame(rows), pd.DataFrame(cashflow), payments
    )


def borrows_for_living_costs(
    profile: UserProfile,
    assets: Iterable[Asset],
    withdrawal: WithdrawalPlan | None = None,
    *,
    top_up_notgroschen: bool = True,
) -> bool:
    """Return whether the plan borrows for living costs in any month.

    That is the case when the pensions, the other income and the withdrawable
    assets of a retirement month do not cover its withdrawal together with
    the income tax and the insurance of the month. Debt from a
    purchase or a loan payment does not count by itself. It counts as soon as
    it leaves too little for the living costs.

    Runs the same months as :func:`forecast_wealth`, but stops at the first
    such month and builds no frame, so it is much faster.

    Args:
        profile: User profile values for the forecast.
        assets: Asset definitions and cashflows.
        withdrawal: Withdrawal configuration after retirement.
        top_up_notgroschen: Whether the ETFs refill a Notgroschen below its
            buffer amount in retirement, as in :func:`forecast_wealth`.

    Returns:
        Whether at least one cent is borrowed for living costs.

    Raises:
        ValueError: If inputs are invalid.
        OverflowError: If an input is so large that a result is not finite.
    """
    for _, state, _ in _simulate(
        profile, assets, withdrawal, top_up_notgroschen=top_up_notgroschen
    ):
        if not math.isfinite(sum(state.balances) - state.debt):
            raise OverflowError("The forecast exceeds the largest number")
        if state.borrowed_living_costs >= _SMALLEST_PAYMENT:
            return True
    return False
