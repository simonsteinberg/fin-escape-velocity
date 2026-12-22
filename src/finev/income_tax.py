"""German income tax: tariff, solidarity surcharge and taxable income.

Pure functions without I/O or timeline. They use the tariff of one year
(``EST_*`` in ``config.json``). ``index`` scales every euro limit, so a forecast
can let the limits grow with inflation. Amounts are euros per year.

The law rounds the taxable income and the tax down to whole euros. These
functions do not round, so that small changes have small effects. The result is
less than two euros a year (four for couples) above the official one.

The rules and their simplifications are described in
``docs/specs/income-tax.md``, the sources in ``docs/sources/income-tax.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

from finev.config import EstConfig, FinevConfig
from finev.models import FilingStatus
from finev.social_insurance import Contributions


@dataclass(frozen=True, slots=True)
class PersonIncome:
    """Income of one person in one year, in euros before allowances.

    Attributes:
        wages: Gross wages. A mini-job does not belong here, because the
            employer pays its tax.
        state_pension: Gross state pension.
        state_pension_tax_free: The part of it that stays free of tax, see
            :func:`state_pension_tax_free`.
        payouts_taxable: Taxable part of occupational pensions and subsidised
            payouts (§ 22 Nr. 5 EStG), see :func:`taxable_payout`. The relief
            for people above 64 counts all of it, so for them the part taxed
            with the Ertragsanteil belongs into the next field.
        ertragsanteil_taxable: Taxable part of payouts taxed with the
            Ertragsanteil, which is
            ``taxable_payout(amount * (1 - untaxed_share), 0.0, ...)``. It is
            taxed like ``payouts_taxable`` but gets no relief.
    """

    wages: float = 0.0
    state_pension: float = 0.0
    state_pension_tax_free: float = 0.0
    payouts_taxable: float = 0.0
    ertragsanteil_taxable: float = 0.0


def income_tax(
    taxable_income: float,
    config: FinevConfig,
    *,
    status: FilingStatus = FilingStatus.SINGLE,
    index: float = 1.0,
) -> float:
    """Return the income tax by the tariff of § 32a EStG.

    Args:
        taxable_income: Taxable income (zvE) of the year; of both partners
            together for a couple. Zero or less is free of tax.
        config: Loaded configuration.
        status: Single or joint assessment.
        index: Factor on all euro limits.

    Returns:
        Income tax in euros, not rounded, without surcharges.
    """
    scale = _scale(status, index)
    return scale * _basic_tariff(taxable_income / scale, config.est)


def solidarity_surcharge(
    tax: float,
    config: FinevConfig,
    *,
    status: FilingStatus = FilingStatus.SINGLE,
    index: float = 1.0,
) -> float:
    """Return the solidarity surcharge on an income tax (§§ 3, 4 SolzG).

    Args:
        tax: Income tax of the year in euros.
        config: Loaded configuration.
        status: Single or joint assessment. A couple has twice the limit.
        index: Factor on the exemption limit.

    Returns:
        Zero up to the exemption limit, then a share of the excess until the
        full rate on the whole income tax is reached.
    """
    limit = config.est.soli_freigrenze_euro * _scale(status, index)
    if tax <= limit:
        return 0.0
    return min(
        tax * config.etf.solidaritaetszuschlag,
        (tax - limit) * config.est.soli_milderungssatz,
    )


def total_tax(
    taxable_income: float,
    config: FinevConfig,
    *,
    status: FilingStatus = FilingStatus.SINGLE,
    index: float = 1.0,
) -> float:
    """Return income tax, solidarity surcharge and church tax together.

    Args:
        taxable_income: Taxable income (zvE) of the year in euros.
        config: Loaded configuration. The church tax rate is
            ``ETF_KIRCHENSTEUER``, as for the capital gains tax.
        status: Single or joint assessment.
        index: Factor on all euro limits.

    Returns:
        All taxes on the income in euros.
    """
    tax = income_tax(taxable_income, config, status=status, index=index)
    return (
        tax
        + solidarity_surcharge(tax, config, status=status, index=index)
        + tax * config.etf.kirchensteuer
    )


def tax_saving(
    taxable_income: float,
    deduction: float,
    config: FinevConfig,
    *,
    status: FilingStatus = FilingStatus.SINGLE,
    index: float = 1.0,
) -> float:
    """Return how much tax an extra deduction saves.

    Args:
        taxable_income: Taxable income (zvE) before the deduction.
        deduction: Extra deduction in euros, e.g. under § 10a EStG.
        config: Loaded configuration.
        status: Single or joint assessment.
        index: Factor on all euro limits.

    Returns:
        Difference of :func:`total_tax` without and with the deduction.
    """
    return total_tax(
        taxable_income, config, status=status, index=index
    ) - total_tax(
        taxable_income - deduction, config, status=status, index=index
    )


def marginal_tax_rate(
    taxable_income: float,
    config: FinevConfig,
    *,
    status: FilingStatus = FilingStatus.SINGLE,
    index: float = 1.0,
) -> float:
    """Return the share of the next euro of income that goes into taxes.

    Args:
        taxable_income: Taxable income (zvE) of the year in euros.
        config: Loaded configuration.
        status: Single or joint assessment.
        index: Factor on all euro limits.

    Returns:
        Marginal rate as a fraction, with all surcharges.
    """
    return tax_saving(
        taxable_income + 1, 1.0, config, status=status, index=index
    )


def state_pension_tax_free(
    yearly_pension: float, start_year: int, config: FinevConfig
) -> float:
    """Return the part of a state pension that stays free of tax.

    The law fixes this amount in euros for life, so later increases of the
    pension are taxed in full.

    Args:
        yearly_pension: Gross pension of the first full year in euros.
        start_year: Calendar year in which the pension starts.
        config: Loaded configuration.

    Returns:
        Tax-free amount per year in euros.
    """
    table = config.est.besteuerungsanteil_ab_rentenbeginn_jahr
    return yearly_pension * (1 - table.at(start_year))


def taxable_payout(
    amount: float, untaxed_share: float, start_age: int, config: FinevConfig
) -> float:
    """Return the taxable part of an occupational pension for life.

    Args:
        amount: Gross payout in euros.
        untaxed_share: Share of the payout that comes from untaxed or
            subsidised contributions, from 0 to 1. It is taxed in full. It is 1
            for a bAV from salary conversion. VBL states it for a VBLklassik
            pension.
        start_age: Completed age at the start of the pension. It sets the
            taxable share (Ertragsanteil) of the rest.
        config: Loaded configuration.

    Returns:
        Taxable part in euros (§ 22 Nr. 5 Satz 1 and Satz 2 a EStG).
    """
    table = config.est.ertragsanteil_ab_rentenbeginn_alter
    rest = 1 - untaxed_share
    return amount * (untaxed_share + rest * table.at(start_age))


def deductible_contributions(
    contributions: Contributions,
    config: FinevConfig,
    *,
    sick_pay: bool,
    others: Contributions | None = None,
    index: float = 1.0,
) -> float:
    """Return which part of the contributions lowers the taxable income.

    Args:
        contributions: Own contributions of one person in one year.
        config: Loaded configuration.
        sick_pay: Whether the health contribution gives a claim to sick pay,
            as for employees. Pensioners have none.
        others: Further contributions of the same person without a claim to
            sick pay, such as those on a pension next to a job.
        index: Factor on all euro limits.

    Returns:
        Deductible amount in euros (§ 10 EStG). Unemployment insurance counts
        only as far as health and care insurance leave room under the cap.
    """
    health = contributions.health
    if sick_pay:
        health *= 1 - config.est.krankengeld_kuerzung
    if others is not None:
        health += others.health
        contributions += others
    basic = health + contributions.care
    cap = config.est.sonstige_vorsorge_hoechstbetrag_euro * index
    # The 4 percent cut from health insurance also falls under the cap.
    other = (
        contributions.health + contributions.care + contributions.unemployment
    )
    return contributions.pension + max(basic, min(other, cap))


def old_age_relief(
    base: float,
    relief_year: int | None,
    config: FinevConfig,
    *,
    index: float = 1.0,
) -> float:
    """Return the relief for people above 64 (Altersentlastungsbetrag).

    The year fixes the percentage and the maximum for life (§ 24a EStG).

    Args:
        base: Income of one person that counts, see
            :func:`old_age_relief_base`.
        relief_year: Calendar year after the person's 64th birthday, which is
            the first year with the relief. None means no relief, so pass None
            for all earlier years.
        config: Loaded configuration.
        index: Factor on the maximum.

    Returns:
        Relief in euros per year, not rounded.
    """
    if relief_year is None:
        return 0.0
    rate = config.est.altersentlastung_satz_ab_jahr.at(relief_year)
    limits = config.est.altersentlastung_hoechstbetrag_euro_ab_jahr
    return min(max(base, 0.0) * rate, limits.at(relief_year) * index)


def old_age_relief_base(
    income: PersonIncome, config: FinevConfig, *, index: float = 1.0
) -> float:
    """Return the income that counts for :func:`old_age_relief`.

    Args:
        income: Gross income of the person in the year.
        config: Loaded configuration.
        index: Factor on the lump sum for pensions.

    Returns:
        Gross wages and fully taxed payouts in euros. The state pension and
        payouts taxed with the Ertragsanteil do not count. The lump sum for
        pensions lowers those two first.
    """
    return income.wages + min(
        income.payouts_taxable, _net_pensions(income, config, index)
    )


def person_taxable_income(
    income: PersonIncome,
    deductible: float,
    config: FinevConfig,
    *,
    relief_year: int | None = None,
    index: float = 1.0,
) -> float:
    """Return one person's part of the taxable income (zvE).

    For a couple, add the results of both partners and use
    ``FilingStatus.MARRIED``.

    Args:
        income: Gross income of the person in the year.
        deductible: Result of :func:`deductible_contributions`.
        config: Loaded configuration.
        relief_year: Calendar year after this person's 64th birthday, or None
            without relief, see :func:`old_age_relief`.
        index: Factor on the allowances.

    Returns:
        Income after allowances and deductions in euros. It can be negative,
        which lowers the joint income of a couple.
    """
    est = config.est
    wages = max(income.wages - est.arbeitnehmer_pauschbetrag_euro * index, 0.0)
    relief = old_age_relief(
        old_age_relief_base(income, config, index=index),
        relief_year,
        config,
        index=index,
    )
    return (
        wages
        + _net_pensions(income, config, index)
        - relief
        - deductible
        - est.sonderausgaben_pauschbetrag_euro * index
    )


def _net_pensions(
    income: PersonIncome, config: FinevConfig, index: float
) -> float:
    """Return the taxable pensions and payouts less their lump sum."""
    pensions = (
        max(income.state_pension - income.state_pension_tax_free, 0.0)
        + income.payouts_taxable
        + income.ertragsanteil_taxable
    )
    return max(pensions - config.est.renten_pauschbetrag_euro * index, 0.0)


def _scale(status: FilingStatus, index: float) -> float:
    """Return the factor between the basic tariff and the given case.

    Splitting is twice the tax on half the income, and scaling all limits by
    ``index`` is ``index`` times the tax on the income divided by it.
    """
    return 2 * index if status is FilingStatus.MARRIED else index


def _basic_tariff(income: float, est: EstConfig) -> float:
    """Return the tax of one person by the zones of § 32a Abs. 1 EStG."""
    if income <= est.grundfreibetrag_euro:
        return 0.0
    if income <= est.zone_2_bis_euro:
        y = (income - est.grundfreibetrag_euro) / 10_000
        return (est.zone_2_quadratisch * y + est.zone_2_linear) * y
    if income <= est.zone_3_bis_euro:
        z = (income - est.zone_2_bis_euro) / 10_000
        return (
            est.zone_3_quadratisch * z + est.zone_3_linear
        ) * z + est.zone_3_sockel_euro
    if income <= est.zone_4_bis_euro:
        return est.zone_4_satz * income - est.zone_4_abzug_euro
    return est.zone_5_satz * income - est.zone_5_abzug_euro
