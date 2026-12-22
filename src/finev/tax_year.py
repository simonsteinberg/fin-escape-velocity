"""Income tax and social insurance of one tax year of a forecast.

Pure functions without a timeline: the engine (:mod:`finev.forecast`) hands
over the gross income of every month of a tax year and gets back what is
withheld in each of them. The calculators behind it are
:mod:`finev.income_tax` and :mod:`finev.social_insurance`.

A tax year is a year of age. The rules, the choices and their effects are
described in ``docs/specs/income-tax.md``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache

from finev.config import FinevConfig, SvConfig
from finev.income_tax import (
    PersonIncome,
    deductible_contributions,
    person_taxable_income,
    tax_saving,
    total_tax,
)
from finev.models import FilingStatus
from finev.social_insurance import (
    Contributions,
    employee_contributions,
    pensioner_contributions,
    voluntary_contributions,
)

_MONTHS = 12
_NOTHING = Contributions()


@dataclass(frozen=True, slots=True)
class Person:
    """What the tax and the contributions of a year depend on besides income.

    Attributes:
        config: Loaded configuration.
        retired: Whether the year lies in retirement. The retirement falls on
            a birthday, so a tax year is never split by it.
        salary: Gross salary of the whole year, zero in retirement. It is not
            part of the forecast, so only the additional tax counts.
        status: Single or joint assessment.
        partner_income: Taxable income of the partner in the year.
        childless: Whether the childless surcharge of care insurance is due.
        full_pensioner: Whether a full old-age pension is drawn after the
            regular retirement age, which frees a job from pension and
            unemployment insurance.
        relief_year: Calendar year that fixes the relief for people above 64,
            or None while there is none.
        capital_gains: Taxable gains from ETF sales in the year before.
            Voluntary members pay contributions on them.
    """

    config: FinevConfig = field(hash=False)
    retired: bool = True
    salary: float = 0.0
    status: FilingStatus = FilingStatus.SINGLE
    partner_income: float = 0.0
    childless: bool = False
    full_pensioner: bool = False
    relief_year: int | None = None
    capital_gains: float = 0.0


@dataclass(frozen=True, slots=True)
class MonthIncome:
    """Gross income of one month, in euros of that month.

    Attributes:
        index: Price level of the month, the factor on all euro limits.
        state_pension: State pension.
        state_pension_tax_free: The part of it that is free of tax.
        occupational: VBLklassik pensions and bAV payouts of the month.
        occupational_base: The same for the contributions: a one-time payment
            counts with 1/120 in each of the following 120 months.
        wage: Wages of all jobs above the mini-job limit.
        mini_jobs: Wages of the mini-jobs, free of tax for the employee.
        depot_taxable: Taxable part of the Altersvorsorgedepot payout.
        depot_base: The depot payout for the contributions of a voluntary
            member, with 1/120 of a one-time payment.
    """

    index: float = 1.0
    state_pension: float = 0.0
    state_pension_tax_free: float = 0.0
    occupational: float = 0.0
    occupational_base: float = 0.0
    wage: float = 0.0
    mini_jobs: float = 0.0
    depot_taxable: float = 0.0
    depot_base: float = 0.0

    @property
    def taxed(self) -> float:
        """Return the gross income that is subject to income tax."""
        return (
            self.state_pension
            + self.occupational
            + self.wage
            + self.depot_taxable
        )


@dataclass(frozen=True, slots=True)
class YearCharges:
    """What a tax year costs, month by month.

    Attributes:
        tax: Income tax withheld in each month. The sum is the tax of the
            year.
        insurance: Social insurance contributions of each month.
        taxable_income: Taxable income (zvE) of the year, of both partners
            together for a couple and with the salary.
        index: Factor on the euro limits of the tax.
    """

    tax: tuple[float, ...]
    insurance: tuple[float, ...]
    taxable_income: float
    index: float

    def saving(self, person: Person) -> Callable[[float], float]:
        """Return the function from an extra deduction to the tax it saves."""

        def saved(deduction: float) -> float:
            return tax_saving(
                self.taxable_income,
                deduction,
                person.config,
                status=person.status,
                index=self.index,
            )

        return saved


def split_jobs(
    wages: Sequence[float], index: float, sv: SvConfig
) -> tuple[float, float]:
    """Split the wages of a month into insured jobs and mini-jobs.

    Args:
        wages: Gross monthly wage of each job.
        index: Factor on all euro limits.
        sv: Social insurance parameters.

    Returns:
        The sum of the insured wages and that of the mini-jobs. Mini-jobs
        that exceed the limit together are insured jobs (§ 8 Abs. 2 SGB IV).
    """
    limit = sv.minijob_grenze_monat_euro * index
    # A wage at the limit rises with the limit, so only noise separates them.
    limit *= 1 + 1e-9
    small = sum(wage for wage in wages if wage <= limit)
    large = sum(wage for wage in wages if wage > limit)
    if small > limit:
        return large + small, 0.0
    return large, small


@lru_cache(maxsize=4096)
def year_charges(
    months: tuple[MonthIncome, ...], person: Person
) -> YearCharges:
    """Return the income tax and the contributions of one tax year.

    The tax is that on the whole income of the year, and it is withheld in
    proportion to the taxed income of each month. So every month has the same
    rate, and no month owes more than it receives.

    Results are remembered, because the retirement search asks for the same
    years again and again.

    Args:
        months: Gross income of each month of the year in the forecast.
        person: Circumstances of the year.

    Returns:
        The charges of each month. The tax is negative if the contributions
        of the user save tax on the income of the partner.
    """
    config = person.config
    jobs, minis, pensions = _NOTHING, 0.0, _NOTHING
    insurance = []
    salary = _insured_salary(person, months[0].index)
    for month in months:
        job, mini, pension = _month_contributions(month, salary, person)
        jobs += job
        minis += mini
        pensions += pension
        insurance.append(job.total + mini + pension.total)
    index = sum(month.index for month in months) / len(months)
    sick_pay = not person.full_pensioner
    own = _NOTHING
    if salary:
        own = employee_contributions(
            salary / _MONTHS,
            config,
            childless=person.childless,
            pension_insured=sick_pay,
            index=index,
        ).scaled(_MONTHS)

    def taxable(income: PersonIncome, paid: float) -> float:
        return person_taxable_income(
            income, paid, config, relief_year=person.relief_year, index=index
        )

    # Without a salary, only the partner has other income.
    without = person.partner_income
    if salary:
        without += taxable(
            PersonIncome(wages=salary),
            deductible_contributions(
                own, config, sick_pay=sick_pay, index=index
            ),
        )
    taxed = [month.taxed for month in months]
    extra = sum(taxed)
    deducted = jobs + pensions
    if extra <= 0 and deducted.total <= 0:
        return YearCharges(
            (0.0,) * len(months), tuple(insurance), without, index
        )
    income = PersonIncome(
        wages=salary + sum(month.wage for month in months),
        state_pension=sum(month.state_pension for month in months),
        state_pension_tax_free=sum(
            month.state_pension_tax_free for month in months
        ),
        payouts_taxable=sum(
            month.occupational + month.depot_taxable for month in months
        ),
    )
    total = person.partner_income + taxable(
        income,
        deductible_contributions(
            own + jobs, config, sick_pay=sick_pay, others=pensions, index=index
        ),
    )
    tax = total_tax(
        total, config, status=person.status, index=index
    ) - total_tax(without, config, status=person.status, index=index)
    # A saving can only come from the contributions, so it is spread like
    # them and never exceeds them.
    weights = insurance if tax < 0 else taxed
    whole = sum(weights)
    if tax == 0 or whole <= 0:
        spread = (0.0,) * len(months)
    else:
        rate = max(tax / whole, -1.0)
        spread = tuple(rate * weight for weight in weights)
    return YearCharges(spread, tuple(insurance), total, index)


def _insured_salary(person: Person, index: float) -> float:
    """Return the yearly salary, or zero for a mini-job, which is tax-free."""
    limit = person.config.sv.minijob_grenze_monat_euro * index
    return person.salary if person.salary / _MONTHS > limit else 0.0


def _month_contributions(
    month: MonthIncome, salary: float, person: Person
) -> tuple[Contributions, float, Contributions]:
    """Return the contributions on jobs, on mini-jobs and on all the rest.

    Next to a salary only the additional contributions count, because the
    user pays the others from the net salary.
    """
    config, index = person.config, month.index

    def on_wage(wage: float) -> Contributions:
        return employee_contributions(
            wage,
            config,
            childless=person.childless,
            pension_insured=not person.full_pensioner,
            index=index,
        )

    paid = salary / _MONTHS
    jobs = _NOTHING
    if month.wage > 0:
        jobs = on_wage(paid + month.wage)
        if paid:
            jobs += on_wage(paid).scaled(-1)
    # Rounding must not lift a mini-job at the limit above it.
    limit = config.sv.minijob_grenze_monat_euro * index * (1 - 1e-9)
    mini = on_wage(min(month.mini_jobs, limit)).total
    if person.retired and month.state_pension <= 0 and month.wage <= 0:
        sv = config.sv
        gains = max(
            person.capital_gains
            - sv.kapitalertrag_werbungskosten_euro * index,
            0.0,
        )
        return (
            jobs,
            mini,
            voluntary_contributions(
                month.occupational_base,
                month.depot_base + gains / _MONTHS,
                month.mini_jobs,
                config,
                childless=person.childless,
                index=index,
            ),
        )
    if month.state_pension <= 0 and month.occupational_base <= 0:
        return jobs, mini, _NOTHING
    return (
        jobs,
        mini,
        pensioner_contributions(
            month.state_pension,
            month.occupational_base,
            config,
            wage=paid + month.wage,
            childless=person.childless,
            index=index,
        ),
    )
