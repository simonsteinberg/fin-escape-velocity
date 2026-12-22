"""Rules of the Altersvorsorgedepot: subsidy, payout plan and taxation.

Pure calculations for the state-subsidised pension depot available from 2027.
All statutory amounts come from :class:`~finev.config.AvdConfig`; the sources
are collected in ``docs/sources/altersvorsorgedepot.md``. The forecast engine
owns the balance and the timeline and asks this module what to pay in, what
the state adds, and what a payout costs in tax.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from finev.config import AvdConfig
from finev.models import Asset

#: Returns the income tax that an extra deduction from the income saves.
type TaxSaving = Callable[[float], float]


@dataclass(frozen=True)
class YearlySubsidy:
    """State support for one contribution year.

    Attributes:
        grundzulage: Basic allowance, paid into the depot.
        kinderzulage: Child allowance for all children, paid into the depot.
        bonus: One-time bonus for young savers, paid into the depot.
        tax_refund: Extra tax relief (§ 10a EStG), paid to the person.
    """

    grundzulage: float = 0.0
    kinderzulage: float = 0.0
    bonus: float = 0.0
    tax_refund: float = 0.0

    @property
    def paid_into_depot(self) -> float:
        """Return the sum of all allowances credited to the depot."""
        return self.grundzulage + self.kinderzulage + self.bonus


def grundzulage(contribution: float, rules: AvdConfig) -> float:
    """Return the basic allowance for a year's own contributions (§ 84).

    Args:
        contribution: Own contributions paid in the contribution year.
        rules: Statutory parameters.

    Returns:
        The allowance in euros, zero below the minimum own contribution.
    """
    if contribution < rules.mindesteigenbeitrag_euro:
        return 0.0
    first_tier = min(contribution, rules.grundzulage_stufe_1_bis_euro)
    second_tier = (
        min(contribution, rules.gefoerderter_hoechstbeitrag_euro) - first_tier
    )
    return (
        first_tier * rules.grundzulage_stufe_1_satz
        + second_tier * rules.grundzulage_stufe_2_satz
    )


def kinderzulage(
    contribution: float, children: int, rules: AvdConfig
) -> float:
    """Return the child allowance for a year's own contributions (§ 85).

    Args:
        contribution: Own contributions paid in the contribution year.
        children: Number of children with Kindergeld.
        rules: Statutory parameters.

    Returns:
        The allowance for all children in euros, zero below the minimum own
        contribution.
    """
    if contribution < rules.mindesteigenbeitrag_euro:
        return 0.0
    per_child = min(
        contribution * rules.kinderzulage_satz, rules.kinderzulage_max_euro
    )
    return per_child * children


def tax_refund(
    contribution: float,
    allowance: float,
    tax_saving: TaxSaving,
    rules: AvdConfig,
) -> float:
    """Return the tax relief beyond the allowance (§ 10a, Günstigerprüfung).

    Contributions up to the subsidised maximum plus the allowance due are
    deductible; the tax saved is paid out only as far as it exceeds the
    allowance, which the saver has already received.

    Args:
        contribution: Own contributions paid in the contribution year.
        allowance: Basic plus child allowance for that year. The one-time
            bonus must be left out (§ 10a Abs. 1 Satz 6).
        tax_saving: Tax that a deduction from the income of the year saves.
        rules: Statutory parameters.

    Returns:
        The refund in euros, never negative.
    """
    deductible = (
        min(contribution, rules.gefoerderter_hoechstbeitrag_euro) + allowance
    )
    return max(tax_saving(deductible) - allowance, 0.0)


def yearly_subsidy(
    contribution: float,
    *,
    children: int,
    bonus_due: bool,
    tax_saving: TaxSaving,
    rules: AvdConfig,
) -> YearlySubsidy:
    """Return the complete state support for one contribution year.

    Args:
        contribution: Own contributions actually paid in the year.
        children: Number of children with Kindergeld in that year.
        bonus_due: Whether the one-time bonus for young savers is still open
            and the age condition is met.
        tax_saving: Tax that a deduction from the income of the year saves.
        rules: Statutory parameters.

    Returns:
        The allowances and the tax refund.
    """
    if contribution <= 0:
        return YearlySubsidy()
    basic = grundzulage(contribution, rules)
    child = kinderzulage(contribution, children, rules)
    return YearlySubsidy(
        grundzulage=basic,
        kinderzulage=child,
        bonus=(
            rules.berufseinsteigerbonus_euro if bonus_due and basic > 0 else 0
        ),
        tax_refund=tax_refund(contribution, basic + child, tax_saving, rules),
    )


def support_for_year(
    asset: Asset,
    paid: float,
    year_start_age_months: int,
    *,
    bonus_open: bool,
    tax_saving: TaxSaving,
    rules: AvdConfig,
) -> YearlySubsidy:
    """Return the state support for one contribution year of a depot.

    Applies the age conditions: the bonus needs a saver below the age limit,
    the child allowance a Kindergeld that still runs, both at the start of the
    contribution year.

    Args:
        asset: The depot asset.
        paid: Own contributions actually paid in the year.
        year_start_age_months: Age in months when the year starts.
        bonus_open: Whether the one-time bonus has not been granted yet.
        tax_saving: Tax that a deduction from the income of the year saves.
        rules: Statutory parameters.

    Returns:
        The allowances and the tax refund.
    """
    return yearly_subsidy(
        paid,
        children=(
            asset.avd_children
            if child_benefit_runs(asset, year_start_age_months)
            else 0
        ),
        bonus_due=bonus_open
        and year_start_age_months
        < rules.berufseinsteigerbonus_unter_alter * 12,
        tax_saving=tax_saving,
        rules=rules,
    )


def child_benefit_runs(asset: Asset, age_months: int) -> bool:
    """Return whether the user still receives Kindergeld at this age.

    Args:
        asset: The depot asset; without an end age the Kindergeld never ends.
        age_months: The user's age in months.

    Returns:
        ``True`` while the Kindergeld runs.
    """
    end_age = asset.avd_child_benefit_end_age
    return end_age is None or age_months < end_age * 12


def contribution_stop(asset: Asset, retirement_age_months: int) -> int:
    """Return the age in months from which nothing is paid into the depot.

    Args:
        asset: The depot asset.
        retirement_age_months: Retirement age in months.

    Returns:
        The payout start, or an earlier retirement unless the saver keeps
        paying in after it.
    """
    payout_start = asset.avd_payout_start_age * 12
    if asset.avd_contribute_after_retirement:
        return payout_start
    return min(retirement_age_months, payout_start)


def retires_before_payout(
    asset: Asset, start_age_months: int, retirement_age_months: int
) -> bool:
    """Return whether contribution months lie between retirement and payout.

    Only then does ``avd_contribute_after_retirement`` change the forecast.

    Args:
        asset: The depot asset.
        start_age_months: Age in months at the forecast start.
        retirement_age_months: Retirement age in months.

    Returns:
        ``True`` if at least one such month is still ahead.
    """
    first_month = max(retirement_age_months, start_age_months + 1)
    return first_month < asset.avd_payout_start_age * 12


def contribution_year(months_run: int) -> int:
    """Return the 0-based contribution year of a forecast month.

    The first payment falls in month 1, so months 1 to 12 form year 0. The
    annual adaption of a depot contribution steps on the same boundary, which
    keeps all twelve payments of a year equal.

    Args:
        months_run: Months since the forecast start, at least 1.

    Returns:
        The contribution year, starting at zero.
    """
    return (months_run - 1) // 12


def _payments_in_year(year: int, start_age: int, stop_age: int) -> int:
    """Return how many monthly payments fall into a contribution year."""
    return min(max(stop_age - start_age - 1 - year * 12, 0), 12)


def first_year_support(
    asset: Asset,
    start_age_months: int,
    retirement_age_months: int,
    tax_saving: TaxSaving,
    rules: AvdConfig,
) -> tuple[float, YearlySubsidy]:
    """Return what the first contribution year of a forecast brings.

    Args:
        asset: The depot asset.
        start_age_months: Age in months at the forecast start.
        retirement_age_months: Retirement age in months.
        tax_saving: Tax that a deduction from the income of the year saves.
        rules: Statutory parameters.

    Returns:
        The own contributions of that year and the state support for them.
    """
    paid = asset.monthly_contribution * _payments_in_year(
        0, start_age_months, contribution_stop(asset, retirement_age_months)
    )
    return paid, support_for_year(
        asset,
        paid,
        start_age_months,
        bonus_open=DepotLedger.open_for(asset).bonus_open,
        tax_saving=tax_saving,
        rules=rules,
    )


def first_capped_year(
    asset: Asset,
    start_age_months: int,
    retirement_age_months: int,
    rules: AvdConfig,
) -> int | None:
    """Return the forecast year in which Dynamik hits the contribution cap.

    Args:
        asset: The depot asset.
        start_age_months: Age in months at the forecast start.
        retirement_age_months: Retirement age in months.
        rules: Statutory parameters.

    Returns:
        The 1-based forecast year from which the plan would pay in more than
        the contract may accept, or ``None`` when that never happens before
        the contributions stop.
    """
    stop_age = contribution_stop(asset, retirement_age_months)
    year = 0
    while payments := _payments_in_year(year, start_age_months, stop_age):
        planned = asset.monthly_contribution_at(year) * payments
        if planned > rules.hoechsteinzahlung_euro:
            return year + 1
        year += 1
    return None


def monthly_payout(balance: float, remaining_months: int) -> float:
    """Return the monthly instalment set at a review date of the payout plan.

    The law asks for at least 80% of the remaining capital divided by the
    remaining months; this plan pays out the full 100%, so the instalment does
    not count on future gains and grows when they arrive.

    Args:
        balance: Capital left at the review date.
        remaining_months: Months until the plan ends, at least one.

    Returns:
        The instalment until the next review.
    """
    return balance / remaining_months


def plan_instalment(
    balance: float,
    age_months: int,
    start: int,
    end: int,
    fixed: float | None,
) -> tuple[float, float]:
    """Return one month of a payout plan that uses up a balance.

    The instalment is fixed at the start and reviewed every twelve months. The
    last one pays out whatever is left, so the plan ends at exactly zero. An
    Altersvorsorgedepot and a bAV with monthly payouts share this plan.

    Args:
        balance: Capital left before this payout.
        age_months: Age in months, from ``start`` to the month before ``end``.
        start: Age in months of the first payout.
        end: Age in months at which the plan is used up.
        fixed: The instalment fixed at the last review, if any.

    Returns:
        The instalment that is fixed now, and the gross payout of this month.
    """
    remaining_months = end - age_months
    if fixed is None or (age_months - start) % 12 == 0:
        fixed = monthly_payout(balance, remaining_months)
    return fixed, balance if remaining_months == 1 else min(fixed, balance)


@dataclass
class DepotLedger:
    """What the depot must remember between months besides its balance.

    Unsubsidised capital is tracked as a *share* of the balance: growth and
    proportional payouts leave the share unchanged, so only payments into the
    depot have to update it.

    Attributes:
        bonus_open: Whether the one-time bonus can still be granted.
        year_contributions: Own contributions paid in the running
            contribution year.
        unsubsidised_share: Share of the balance resting on contributions
            that were not subsidised (own contributions plus their gains).
        unsubsidised_paid_in: Unsubsidised contributions not yet paid out.
        instalment: Monthly payout fixed at the last review, if any.
    """

    bonus_open: bool
    year_contributions: float = 0.0
    unsubsidised_share: float = 0.0
    unsubsidised_paid_in: float = 0.0
    instalment: float | None = None

    @classmethod
    def open_for(cls, asset: Asset) -> DepotLedger:
        """Start the bookkeeping for a depot at the forecast start.

        A depot that already holds money has had its first contribution year,
        so the one-time bonus is only open for an empty one.

        Args:
            asset: The depot asset.

        Returns:
            A fresh ledger.
        """
        return cls(bonus_open=asset.current_value <= 0)

    def acceptable(self, amount: float, rules: AvdConfig) -> float:
        """Return how much of a contribution the contract may still take.

        Args:
            amount: Contribution the saver would like to pay.
            rules: Statutory parameters.

        Returns:
            The amount, limited by what the yearly maximum leaves open.
        """
        open_amount = rules.hoechsteinzahlung_euro - self.year_contributions
        return min(amount, max(open_amount, 0.0))

    def accept(self, amount: float, balance: float, rules: AvdConfig) -> float:
        """Take an own contribution, up to the contract's yearly maximum.

        Args:
            amount: Contribution the saver would like to pay.
            balance: Depot balance before the payment.
            rules: Statutory parameters.

        Returns:
            The amount accepted, which the caller adds to the balance.
        """
        paid_before = self.year_contributions
        accepted = self.acceptable(amount, rules)
        self.year_contributions += accepted
        limit = rules.gefoerderter_hoechstbeitrag_euro
        subsidised = min(accepted, max(limit - paid_before, 0.0))
        self._pay_in(subsidised, accepted - subsidised, balance)
        return accepted

    def settle_year(
        self,
        asset: Asset,
        balance: float,
        year_start_age_months: int,
        tax_saving: TaxSaving,
        rules: AvdConfig,
    ) -> YearlySubsidy:
        """Close the contribution year and return its state support.

        Args:
            asset: The depot asset.
            balance: Depot balance before the allowances are credited.
            year_start_age_months: Age in months when the year started.
            tax_saving: Tax that a deduction from the income of the year
                saves.
            rules: Statutory parameters.

        Returns:
            The support; the caller credits ``paid_into_depot`` to the depot
            and ``tax_refund`` to the person.
        """
        paid = self.year_contributions
        self.year_contributions = 0.0
        subsidy = support_for_year(
            asset,
            paid,
            year_start_age_months,
            bonus_open=self.bonus_open,
            tax_saving=tax_saving,
            rules=rules,
        )
        if subsidy.bonus > 0:
            self.bonus_open = False
        if subsidy.paid_into_depot > 0:
            self._pay_in(subsidy.paid_into_depot, 0.0, balance)
        elif subsidy.tax_refund <= 0 and balance > 0:
            # Neither an allowance nor a tax advantage: the year's payments
            # count as unsubsidised after all.
            moved = min(paid, rules.gefoerderter_hoechstbeitrag_euro)
            self.unsubsidised_share = min(
                self.unsubsidised_share + moved / balance, 1.0
            )
            self.unsubsidised_paid_in += moved
        return subsidy

    def taxable_part(
        self,
        payout: float,
        balance: float,
        contract_years: float,
        rules: AvdConfig,
    ) -> float:
        """Return the taxable part of a payout and book it off the ledger.

        Subsidised capital is taxed in full (§ 22 Nr. 5 Satz 1 EStG). For the
        rest only the gain counts (Satz 2 Buchstabe c), and only part of it
        once the contract has run long enough.

        Args:
            payout: Gross amount paid out.
            balance: Depot balance before the payout.
            contract_years: Years the contract has run.
            rules: Statutory parameters.

        Returns:
            The amount subject to income tax.
        """
        if payout <= 0 or balance <= 0:
            return 0.0
        unsubsidised = payout * self.unsubsidised_share
        paid_in = self.unsubsidised_paid_in * min(payout / balance, 1.0)
        self.unsubsidised_paid_in -= paid_in
        gain = max(unsubsidised - paid_in, 0.0)
        if contract_years >= rules.ungefoerdert_mindestlaufzeit_jahre:
            gain *= rules.ungefoerdert_steuerpflichtiger_ertragsanteil
        return payout - unsubsidised + gain

    def _pay_in(
        self, subsidised: float, unsubsidised: float, balance: float
    ) -> None:
        """Update the unsubsidised share for a payment into the depot."""
        new_balance = balance + subsidised + unsubsidised
        if new_balance <= 0:
            return
        self.unsubsidised_share = (
            self.unsubsidised_share * balance + unsubsidised
        ) / new_balance
        self.unsubsidised_paid_in += unsubsidised
