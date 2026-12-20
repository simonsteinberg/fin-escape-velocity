"""Net and gross monthly pay of a job, in both directions.

Pure functions without I/O or timeline, built on :mod:`finev.income_tax` and
:mod:`finev.social_insurance`. The rules, including what happens at the
mini-job limit, are described in ``docs/specs/income-tax.md``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from finev.config import FinevConfig
from finev.income_tax import deductible_contributions, total_tax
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
        status: Single or joint assessment.
        childless: Whether the childless surcharge of care insurance is due.
        pension_insured: See
            :func:`finev.social_insurance.employee_contributions`.
        index: Factor on all euro limits.
    """

    other_taxable_income: float = 0.0
    status: FilingStatus = FilingStatus.SINGLE
    childless: bool = False
    pension_insured: bool = True
    index: float = 1.0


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
    """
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
            contributions.scaled(_MONTHS), config, sick_pay=True
        )
        extra = max(gross * _MONTHS - allowance - deductible, 0.0)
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
