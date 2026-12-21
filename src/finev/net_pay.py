"""Net and gross monthly pay of a job, in both directions.

Pure functions without I/O or timeline, built on :mod:`finev.income_tax` and
:mod:`finev.social_insurance`. The rules, including what happens at the
mini-job limit, are described in ``docs/specs/income-tax.md``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from finev.config import FinevConfig
from finev.income_tax import (
    deductible_contributions,
    old_age_relief,
    total_tax,
)
from finev.models import FilingStatus
from finev.social_insurance import employee_contributions

_MONTHS = 12
_CENT = 0.01
_TOLERANCE_EURO = 1e-7
_FAST_STEPS = 30


@dataclass(frozen=True, slots=True)
class JobCircumstances:
    """What the net pay of a job depends on besides the gross pay.

    Attributes:
        other_taxable_income: Taxable income (zvE) of the year without the
            job, of both partners together for a couple. It may be negative
            when deductions are left over, which then lower the tax on the job.
            Take it from :func:`finev.income_tax.person_taxable_income`, also
            for a person without other income: that gives -36 for the lump sum
            for special expenses, which the default 0 leaves out.
        status: Single or joint assessment.
        childless: Whether the childless surcharge of care insurance is due.
        pension_insured: False for somebody who draws a full old-age pension
            after the regular retirement age. They pay no pension and
            unemployment insurance and have no claim to sick pay, see
            :func:`finev.social_insurance.employee_contributions`.
        relief_year: Calendar year after the 64th birthday of the person with
            the job, or None without relief, see
            :func:`finev.income_tax.old_age_relief`.
        relief_base: Other income of this person that already counts for the
            relief, see :func:`finev.income_tax.old_age_relief_base`. The job
            only adds what is left below the maximum.
        index: Factor on all euro limits.
    """

    other_taxable_income: float = 0.0
    status: FilingStatus = FilingStatus.SINGLE
    childless: bool = False
    pension_insured: bool = True
    relief_year: int | None = None
    relief_base: float = 0.0
    index: float = 1.0

    def __post_init__(self) -> None:
        """Reject values that would give a plausible but wrong result.

        Raises:
            ValueError: If an amount is not finite, ``relief_base`` is
                negative or ``index`` is not above zero.
        """
        if not math.isfinite(self.other_taxable_income):
            raise ValueError("other_taxable_income must be finite.")
        if not (math.isfinite(self.relief_base) and self.relief_base >= 0):
            raise ValueError("relief_base must be finite and not negative.")
        if not (math.isfinite(self.index) and self.index > 0):
            raise ValueError("index must be finite and above 0.")


def net_monthly_pay(
    gross: float, job: JobCircumstances, config: FinevConfig
) -> float:
    """Return what is left of a gross monthly pay.

    The job is assumed to last the whole year. Its tax is the tax on all
    income minus the tax on the other income alone. A mini-job costs the
    employee no tax.

    Args:
        gross: Gross monthly pay in euros.
        job: Other income and personal circumstances.
        config: Loaded configuration.

    Returns:
        Net monthly pay in euros, zero without gross pay. A mini-job below
        about 28 euros has a negative net pay, because the pension
        contribution has a minimum.
    """
    if gross <= 0:
        return 0.0
    return _net_function(job, config)(gross / job.index) * job.index


def gross_monthly_pay(
    net: float, job: JobCircumstances, config: FinevConfig
) -> float:
    """Return the gross monthly pay behind a net monthly pay.

    The result is the smallest gross pay that leaves at least *net*. This
    settles both special cases at the mini-job limit. Where a mini-job and a
    regular job leave the same net pay, the mini-job is chosen. Where no gross
    pay leaves exactly *net*, the pay one cent above the limit is returned,
    which leaves slightly more.

    Args:
        net: Net monthly pay in euros.
        job: Other income and personal circumstances.
        config: Loaded configuration.

    Returns:
        Gross monthly pay in euros, zero without net pay.

    Raises:
        ValueError: If *net* is not finite.
    """
    if not math.isfinite(net):
        raise ValueError("net must be finite.")
    if net <= 0:
        return 0.0
    net_of = _net_function(job, config)
    target = net / job.index
    mini_job_limit = config.sv.minijob_grenze_monat_euro
    regular_start = mini_job_limit + _CENT
    transition_end = config.sv.uebergangsbereich_bis_monat_euro

    if target <= net_of(mini_job_limit):
        gross = _solve(net_of, target, 0.0, mini_job_limit)
    elif target <= net_of(regular_start):
        gross = regular_start
    elif target <= net_of(transition_end):
        gross = _solve(net_of, target, regular_start, transition_end)
    else:
        low, high = transition_end, 2 * max(target, transition_end)
        while net_of(high) < target:
            low, high = high, 2 * high
        gross = _solve(net_of, target, low, high)
    return gross * job.index


def _net_function(
    job: JobCircumstances, config: FinevConfig
) -> Callable[[float], float]:
    """Return net pay as a function of gross pay, in euros of the config year.

    The tax on the other income is the same for every gross pay, so it is
    worked out only once.
    """
    other = job.other_taxable_income / job.index
    other_tax = total_tax(other, config, status=job.status)
    allowance = config.est.arbeitnehmer_pauschbetrag_euro
    relief_base = job.relief_base / job.index
    other_relief = old_age_relief(relief_base, job.relief_year, config)

    def net_of(gross: float) -> float:
        contributions = employee_contributions(
            gross,
            config,
            childless=job.childless,
            pension_insured=job.pension_insured,
        )
        net = gross - contributions.total
        if gross <= config.sv.minijob_grenze_monat_euro:
            return net
        deductible = deductible_contributions(
            contributions.scaled(_MONTHS), config, sick_pay=job.pension_insured
        )
        wages = gross * _MONTHS
        relief = (
            old_age_relief(relief_base + wages, job.relief_year, config)
            - other_relief
        )
        extra = max(wages - allowance - deductible - relief, 0.0)
        tax = total_tax(other + extra, config, status=job.status) - other_tax
        return net - tax / _MONTHS

    return net_of


def _solve(
    function: Callable[[float], float], target: float, low: float, high: float
) -> float:
    """Return where a rising function reaches *target* between two bounds.

    Uses the Illinois variant of regula falsi: it keeps the solution between
    the bounds like bisection, but needs far fewer steps. The rounded
    coefficients of the tariff leave jumps far below a cent between its zones.
    For a target inside such a jump it continues with bisection and returns
    the upper side.
    """
    low_gap = function(low) - target
    high_gap = function(high) - target
    if abs(high_gap) <= _TOLERANCE_EURO:
        return high
    step = side = 0
    while high - low > _TOLERANCE_EURO:
        step += 1
        if step <= _FAST_STEPS:
            guess = (low * high_gap - high * low_gap) / (high_gap - low_gap)
        else:
            guess = (low + high) / 2
            if guess in (low, high):  # no float left between the bounds
                return high
        gap = function(guess) - target
        if abs(gap) <= _TOLERANCE_EURO:
            return guess
        if gap > 0:
            high, high_gap = guess, gap
            if side == 1:
                low_gap /= 2
            side = 1
        else:
            low, low_gap = guess, gap
            if side == -1:
                high_gap /= 2
            side = -1
    return high
