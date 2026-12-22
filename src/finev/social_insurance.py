"""German social insurance contributions.

Those of employees, pensioners and voluntary members of the statutory health
insurance.

Pure functions without I/O or timeline. They use the figures of one year
(``SV_*`` in ``config.json``). ``index`` scales every euro limit, so a forecast
can let the limits grow with inflation. Amounts are euros per month.

The rules and their simplifications are described in
``docs/specs/income-tax.md``, the sources in ``docs/sources/income-tax.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

from finev.config import FinevConfig, SvConfig


@dataclass(frozen=True, slots=True)
class Contributions:
    """What a person pays into each branch of social insurance, in euros."""

    pension: float = 0.0
    unemployment: float = 0.0
    health: float = 0.0
    care: float = 0.0

    @property
    def total(self) -> float:
        """Return the sum over all branches."""
        return self.pension + self.unemployment + self.health + self.care

    def __add__(self, other: Contributions) -> Contributions:
        """Return the sum of two contributions, branch by branch."""
        return Contributions(
            pension=self.pension + other.pension,
            unemployment=self.unemployment + other.unemployment,
            health=self.health + other.health,
            care=self.care + other.care,
        )

    def scaled(self, factor: float) -> Contributions:
        """Return the contributions times *factor*, e.g. 12 for a year."""
        return Contributions(
            pension=self.pension * factor,
            unemployment=self.unemployment * factor,
            health=self.health * factor,
            care=self.care * factor,
        )


def employee_contributions(
    gross: float,
    config: FinevConfig,
    *,
    childless: bool = False,
    pension_insured: bool = True,
    index: float = 1.0,
) -> Contributions:
    """Return the employee's share of the contributions on a wage.

    Args:
        gross: Gross monthly wage in euros.
        config: Loaded configuration.
        childless: Whether the childless surcharge of care insurance is due.
        pension_insured: False for somebody who draws a full old-age pension
            after the regular retirement age. They pay neither pension nor
            unemployment insurance. Without a claim to sick pay, they pay the
            reduced health rate.
        index: Factor on all euro limits.

    Returns:
        The employee's monthly contributions. A mini-job costs only the
        employee's part of the pension contribution.
    """
    sv = config.sv
    wage = gross / index
    if wage <= 0:
        return Contributions()
    if wage <= sv.minijob_grenze_monat_euro:
        pension = _mini_job_pension(wage, sv) if pension_insured else 0.0
        return Contributions(pension=pension * index)

    own_base, full_base = transition_bases(wage, sv)
    pension_base = min(own_base, sv.bemessungsgrenze_rente_monat_euro)
    if not pension_insured:
        pension_base = 0.0
    health_base = min(own_base, sv.bemessungsgrenze_kranken_monat_euro)
    health_rate = _health_rate(sv, sick_pay=pension_insured)
    care = health_base * sv.pflege_beitragssatz / 2
    if childless:
        care += (
            min(full_base, sv.bemessungsgrenze_kranken_monat_euro)
            * sv.pflege_kinderlosenzuschlag
        )
    return Contributions(
        pension=pension_base * sv.rente_beitragssatz / 2 * index,
        unemployment=pension_base * sv.arbeitslosen_beitragssatz / 2 * index,
        health=health_base * health_rate / 2 * index,
        care=care * index,
    )


def transition_bases(wage: float, sv: SvConfig) -> tuple[float, float]:
    """Return the contribution bases of a wage (§ 20 Abs. 2a SGB IV).

    Args:
        wage: Gross monthly wage above the mini-job limit, in euros of the
            year of the configuration.
        sv: Social insurance parameters.

    Returns:
        The base of the employee's share, and the base of the total
        contribution. Both are reduced in the transition range and equal the
        wage above it.
    """
    low = sv.minijob_grenze_monat_euro
    high = sv.uebergangsbereich_bis_monat_euro
    if wage > high:
        return wage, wage
    factor = sv.uebergangsbereich_faktor
    steep = high / (high - low)
    own_base = steep * (wage - low)
    full_base = factor * low + (steep - low / (high - low) * factor) * (
        wage - low
    )
    return own_base, full_base


def pensioner_contributions(
    state_pension: float,
    occupational_pension: float,
    config: FinevConfig,
    *,
    wage: float = 0.0,
    childless: bool = False,
    index: float = 1.0,
) -> Contributions:
    """Return the contributions of a compulsory member on the pensions.

    Args:
        state_pension: Gross monthly state pension in euros.
        occupational_pension: Gross monthly occupational pensions together
            (bAV and VBLklassik). Payouts of a subsidised private contract
            and withdrawals from savings are free and do not belong here.
        config: Loaded configuration.
        wage: Gross monthly wage of an insured job next to the pensions. It
            uses up the ceiling before the occupational pensions, and the
            state pension then has a ceiling of its own (§ 230 SGB V). The
            contributions on the wage itself are not included.
        childless: Whether the childless surcharge of care insurance is due.
        index: Factor on all euro limits.

    Returns:
        The monthly health and care contributions on the pensions. The state
        pension pays half the health rate. Occupational pensions pay the full
        rate above the allowance, and the full care rate from the first euro
        once they exceed it.
    """
    sv = config.sv
    ceiling = sv.bemessungsgrenze_kranken_monat_euro
    state = min(max(state_pension, 0.0) / index, ceiling)
    room = max(ceiling - (wage / index if wage > 0 else state), 0.0)
    occupational = occupational_pension / index
    allowance = sv.versorgungsbezuege_freibetrag_monat_euro
    if occupational <= allowance:
        occupational = allowance_base = 0.0
    else:
        allowance_base = min(occupational - allowance, room)
    care_rate = sv.pflege_beitragssatz
    if childless:
        care_rate += sv.pflege_kinderlosenzuschlag
    health_rate = _health_rate(sv)
    return Contributions(
        health=(state / 2 + allowance_base) * health_rate * index,
        care=(state + min(occupational, room)) * care_rate * index,
    )


def voluntary_contributions(
    occupational_pension: float,
    other_income: float,
    mini_job: float,
    config: FinevConfig,
    *,
    childless: bool = False,
    index: float = 1.0,
) -> Contributions:
    """Return the contributions of a voluntary member (§ 240 SGB V).

    That is somebody who has retired, but neither draws a state pension nor
    has an insured job. The member pays the whole contribution.

    Args:
        occupational_pension: Gross monthly occupational pensions together.
            There is no allowance for voluntary members.
        other_income: Other monthly income that counts, such as capital gains
            and payouts of a private pension contract.
        mini_job: Monthly wage of mini-jobs. Only care insurance counts it.
        config: Loaded configuration.
        childless: Whether the childless surcharge of care insurance is due.
        index: Factor on all euro limits.

    Returns:
        The monthly health and care contributions, on at least the minimum
        base and at most the ceiling. Occupational pensions have the general
        health rate, the rest the reduced one.
    """
    sv = config.sv
    ceiling = sv.bemessungsgrenze_kranken_monat_euro
    minimum = sv.freiwillig_mindestbasis_monat_euro
    occupational = min(occupational_pension / index, ceiling)
    income = min(occupational + other_income / index, ceiling)
    reduced = max(income, minimum) - occupational
    care_base = min(max(income + mini_job / index, minimum), ceiling)
    care_rate = sv.pflege_beitragssatz
    if childless:
        care_rate += sv.pflege_kinderlosenzuschlag
    return Contributions(
        health=(
            occupational * _health_rate(sv)
            + max(reduced, 0.0) * _health_rate(sv, sick_pay=False)
        )
        * index,
        care=care_base * care_rate * index,
    )


def _health_rate(sv: SvConfig, *, sick_pay: bool = True) -> float:
    """Return the health insurance rate with the average additional rate.

    Employees without a claim to sick pay have the reduced rate (§ 243 SGB V).
    So have voluntary members, except on occupational pensions. Pensions have
    the general rate (§§ 247, 248 SGB V).
    """
    rate = (
        sv.kranken_beitragssatz
        if sick_pay
        else sv.kranken_beitragssatz_ermaessigt
    )
    return rate + sv.kranken_zusatzbeitragssatz


def _mini_job_pension(wage: float, sv: SvConfig) -> float:
    """Return the employee's pension contribution in a mini-job.

    The total is due on at least the minimum base. The employer pays a fixed
    rate on the actual wage, the employee pays the rest.
    """
    base = max(wage, sv.minijob_rente_mindestbasis_monat_euro)
    return (
        base * sv.rente_beitragssatz - wage * sv.minijob_rente_arbeitgebersatz
    )
