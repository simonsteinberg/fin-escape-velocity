"""Tests for the income tax rules in :mod:`finev.income_tax`."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from finev.config import get_config
from finev.income_tax import (
    PersonIncome,
    deductible_contributions,
    income_tax,
    marginal_tax_rate,
    old_age_relief,
    old_age_relief_base,
    person_taxable_income,
    solidarity_surcharge,
    state_pension_tax_free,
    tax_saving,
    taxable_payout,
    total_tax,
)
from finev.models import FilingStatus
from finev.social_insurance import Contributions

CONFIG = get_config()
SINGLE = FilingStatus.SINGLE
MARRIED = FilingStatus.MARRIED

# Output of the official calculator of the Federal Ministry of Finance for
# 2026, see docs/sources/income-tax.md: status, zvE, tax, surcharge.
OFFICIAL = [
    (SINGLE, 12_349, 0, 0.0),
    (SINGLE, 17_799, 1_034, 0.0),
    (SINGLE, 17_800, 1_035, 0.0),
    (SINGLE, 25_000, 2_850, 0.0),
    (SINGLE, 40_000, 7_209, 0.0),
    (SINGLE, 60_000, 14_233, 0.0),
    (SINGLE, 69_878, 18_213, 0.0),
    (SINGLE, 69_879, 18_213, 0.0),
    (SINGLE, 80_000, 22_464, 251.56),
    (SINGLE, 120_000, 39_264, 2_159.52),
    (SINGLE, 150_000, 51_864, 2_852.52),
    (SINGLE, 277_825, 105_550, 5_805.25),
    (SINGLE, 277_826, 105_551, 5_805.30),
    (SINGLE, 400_000, 160_529, 8_829.09),
    (MARRIED, 60_000, 8_434, 0.0),
    (MARRIED, 150_000, 40_728, 3.33),
    (MARRIED, 160_000, 44_928, 503.13),
    (MARRIED, 500_000, 187_728, 10_325.04),
]


@pytest.mark.spec("INC-01")
@pytest.mark.parametrize(("status", "income", "tax", "_soli"), OFFICIAL)
def test_income_tax_matches_the_official_calculator(
    status: FilingStatus, income: int, tax: int, _soli: float
) -> None:
    persons = 2 if status is MARRIED else 1
    exact = income_tax(income, CONFIG, status=status)
    # The law rounds down the tax of one person to whole euros.
    assert persons * math.floor(exact / persons) == tax


@pytest.mark.spec("INC-01")
def test_no_tax_up_to_the_basic_allowance() -> None:
    assert income_tax(12_348, CONFIG) == 0.0
    assert income_tax(0, CONFIG) == 0.0
    assert income_tax(-5_000, CONFIG) == 0.0
    assert income_tax(24_696, CONFIG, status=MARRIED) == 0.0
    assert income_tax(24_700, CONFIG, status=MARRIED) > 0.0


@pytest.mark.spec("INC-01")
@pytest.mark.parametrize("limit", [12_348, 17_799, 69_878, 277_825])
def test_tariff_has_no_jump_at_a_zone_limit(limit: int) -> None:
    # The rounded coefficients of the law leave a few cents at most.
    below = income_tax(limit, CONFIG)
    above = income_tax(limit + 0.001, CONFIG)
    assert above == pytest.approx(below, abs=0.07)


@pytest.mark.spec("INC-02")
@pytest.mark.parametrize("income", [20_000, 50_000, 130_000, 700_000])
def test_splitting_is_twice_the_tax_on_half_the_income(income: int) -> None:
    assert total_tax(income, CONFIG, status=MARRIED) == pytest.approx(
        2 * total_tax(income / 2, CONFIG)
    )


@pytest.mark.spec("INC-03")
@pytest.mark.parametrize(("status", "_income", "tax", "soli"), OFFICIAL)
def test_surcharge_matches_the_official_calculator(
    status: FilingStatus, _income: int, tax: int, soli: float
) -> None:
    result = solidarity_surcharge(tax, CONFIG, status=status)
    assert result == pytest.approx(soli, abs=0.01)


@pytest.mark.spec("INC-03")
def test_surcharge_starts_above_the_exemption_limit() -> None:
    assert solidarity_surcharge(20_350, CONFIG) == 0.0
    assert solidarity_surcharge(20_450, CONFIG) == pytest.approx(11.90)
    assert solidarity_surcharge(40_700, CONFIG, status=MARRIED) == 0.0


@pytest.mark.spec("INC-04")
def test_church_tax_is_added_at_the_configured_rate() -> None:
    config = replace(CONFIG, etf=replace(CONFIG.etf, kirchensteuer=0.09))
    assert total_tax(40_000, CONFIG) == income_tax(40_000, CONFIG)
    assert total_tax(40_000, config) == pytest.approx(
        1.09 * income_tax(40_000, CONFIG)
    )


@pytest.mark.spec("INC-05")
def test_tax_saving_uses_the_tariff_not_the_marginal_rate() -> None:
    # 42 percent of 1,000 euros within the fourth zone, plus the surcharge.
    assert tax_saving(150_000, 1_000, CONFIG) == pytest.approx(420 * 1.055)
    # Only the part above the basic allowance saves tax:
    # (914.51 * 0.01 + 1,400) * 0.01 = 14.09.
    assert tax_saving(12_448, 1_800, CONFIG) == pytest.approx(14.09, abs=0.01)
    assert tax_saving(10_000, 1_800, CONFIG) == 0.0


@pytest.mark.spec("INC-05")
@pytest.mark.parametrize(
    ("income", "rate"),
    # Marginal rates shown by the official calculator.
    [(12_349, 0.14), (25_000, 0.2646), (40_000, 0.3165), (60_000, 0.3857)],
)
def test_marginal_rate_matches_the_official_calculator(
    income: int, rate: float
) -> None:
    result = marginal_tax_rate(income, CONFIG)
    assert result == pytest.approx(rate, abs=0.0002)


@pytest.mark.spec("INC-06")
@pytest.mark.parametrize(
    ("start_year", "tax_free"),
    # 12,000 euros times one minus the share in the law's table.
    [
        (2001, 6_000),
        (2005, 6_000),
        (2020, 2_400),
        (2026, 1_920),
        (2040, 1_080),
        (2057, 60),
        (2058, 0),
        (2070, 0),
    ],
)
def test_tax_free_pension_follows_the_start_year(
    start_year: int, tax_free: float
) -> None:
    result = state_pension_tax_free(12_000, start_year, CONFIG)
    assert result == pytest.approx(tax_free)


@pytest.mark.spec("INC-06")
def test_taxable_share_rises_by_half_a_point_a_year() -> None:
    table = CONFIG.est.besteuerungsanteil_ab_rentenbeginn_jahr
    shares = [table.at(year) for year in range(2022, 2059)]
    assert shares == pytest.approx(
        [0.82 + 0.005 * step for step in range(len(shares))]
    )


@pytest.mark.spec("INC-06")
def test_pension_increases_are_taxed_in_full() -> None:
    tax_free = state_pension_tax_free(12_000, 2026, CONFIG)
    before, after = (
        person_taxable_income(
            PersonIncome(
                state_pension=pension, state_pension_tax_free=tax_free
            ),
            0.0,
            CONFIG,
        )
        for pension in (12_000, 13_000)
    )
    # 12,000 - 1,920 - 102 - 36
    assert before == pytest.approx(9_942)
    assert after - before == pytest.approx(1_000)


@pytest.mark.spec("INC-07")
def test_payout_from_untaxed_contributions_is_taxed_in_full() -> None:
    assert taxable_payout(6_000, 1.0, 67, CONFIG) == 6_000


@pytest.mark.spec("INC-07")
@pytest.mark.parametrize(
    ("start_age", "share"),
    [
        (60, 0.22),
        (61, 0.22),
        (62, 0.21),
        (63, 0.20),
        (64, 0.19),
        (65, 0.18),
        (66, 0.18),
        (67, 0.17),
        (68, 0.16),
    ],
)
def test_payout_from_taxed_contributions_is_taxed_by_start_age(
    start_age: int, share: float
) -> None:
    assert taxable_payout(6_000, 0.0, start_age, CONFIG) == pytest.approx(
        6_000 * share
    )
    # Half and half.
    assert taxable_payout(6_000, 0.5, start_age, CONFIG) == pytest.approx(
        3_000 + 3_000 * share
    )


@pytest.mark.spec("INC-08")
def test_allowances_apply_once_per_kind_of_income() -> None:
    income = PersonIncome(
        wages=30_000,
        state_pension=10_000,
        state_pension_tax_free=1_000,
        payouts_taxable=5_000,
    )
    # 30,000 - 1,230 + (10,000 - 1,000 + 5,000) - 102 - 36 - 4,000
    assert person_taxable_income(income, 4_000, CONFIG) == pytest.approx(
        38_632
    )


@pytest.mark.spec("INC-08")
def test_allowances_do_not_exceed_the_income() -> None:
    small = PersonIncome(wages=500, payouts_taxable=50)
    assert person_taxable_income(small, 0.0, CONFIG) == pytest.approx(-36)


@pytest.mark.spec("INC-09")
def test_employee_contributions_lower_the_taxable_income() -> None:
    paid = Contributions(
        pension=3_348, unemployment=468, health=3_150, care=648
    )
    # Pension in full, 96 percent of health, care in full. These exceed the
    # cap of 1,900 euros, so unemployment insurance does not count.
    assert deductible_contributions(
        paid, CONFIG, sick_pay=True
    ) == pytest.approx(3_348 + 3_024 + 648)


@pytest.mark.spec("INC-09")
def test_unemployment_insurance_counts_below_the_cap() -> None:
    paid = Contributions(pension=800, unemployment=100, health=700, care=150)
    assert deductible_contributions(
        paid, CONFIG, sick_pay=True
    ) == pytest.approx(800 + 950)
    near = Contributions(unemployment=100, health=1_600, care=250)
    assert deductible_contributions(
        near, CONFIG, sick_pay=True
    ) == pytest.approx(1_900)


@pytest.mark.spec("INC-09")
def test_pensioners_deduct_their_health_contribution_in_full() -> None:
    paid = Contributions(health=2_500, care=900)
    assert deductible_contributions(
        paid, CONFIG, sick_pay=False
    ) == pytest.approx(3_400)


@pytest.mark.spec("INC-16")
@pytest.mark.parametrize("status", [SINGLE, MARRIED])
@pytest.mark.parametrize("income", [9_000, 16_000, 55_000, 95_000, 600_000])
def test_index_keeps_the_rate_when_income_grows_with_it(
    income: int, status: FilingStatus
) -> None:
    today = total_tax(income, CONFIG, status=status)
    later = total_tax(income * 1.8, CONFIG, status=status, index=1.8)
    assert later == pytest.approx(today * 1.8)


@pytest.mark.spec("INC-16")
def test_index_scales_the_allowances() -> None:
    income = PersonIncome(wages=54_000, payouts_taxable=1_800)
    assert person_taxable_income(
        income, 0.0, CONFIG, index=1.8
    ) == pytest.approx(
        1.8
        * person_taxable_income(
            PersonIncome(wages=30_000, payouts_taxable=1_000), 0.0, CONFIG
        )
    )
    paid = Contributions(unemployment=180, health=2_880, care=450)
    assert deductible_contributions(
        paid, CONFIG, sick_pay=True, index=1.8
    ) == pytest.approx(1.8 * 1_900)
    assert old_age_relief(90_000, 2026, CONFIG, index=1.8) == pytest.approx(
        1.8 * 608
    )


@pytest.mark.spec("INC-17")
def test_relief_is_a_share_of_the_income_up_to_a_maximum() -> None:
    assert old_age_relief(1_000, 2026, CONFIG) == pytest.approx(128)
    assert old_age_relief(4_750, 2026, CONFIG) == pytest.approx(608)
    assert old_age_relief(30_000, 2026, CONFIG) == pytest.approx(608)
    assert old_age_relief(30_000, 2040, CONFIG) == pytest.approx(342)
    assert old_age_relief(30_000, 2001, CONFIG) == pytest.approx(1_900)
    assert old_age_relief(30_000, 2058, CONFIG) == 0.0
    assert old_age_relief(30_000, 2070, CONFIG) == 0.0
    assert old_age_relief(30_000, None, CONFIG) == 0.0


@pytest.mark.spec("INC-17")
def test_relief_table_follows_the_steps_of_the_law() -> None:
    # 1.6 points less a year until 2020, 0.8 until 2022, then 0.4.
    percent = [40.0]
    for year in range(2006, 2059):
        step = 1.6 if year <= 2020 else 0.8 if year <= 2022 else 0.4
        percent.append(percent[-1] - step)
    shares = CONFIG.est.altersentlastung_satz_ab_jahr
    limits = CONFIG.est.altersentlastung_hoechstbetrag_euro_ab_jahr
    years = range(2005, 2059)
    assert [shares.at(year) * 100 for year in years] == pytest.approx(
        percent, abs=1e-9
    )
    # The maximum is always the relief on 4,750 euros.
    assert [limits.at(year) for year in years] == pytest.approx(
        [47.5 * value for value in percent], abs=1e-9
    )


@pytest.mark.spec("INC-17")
def test_relief_counts_wages_and_fully_taxed_payouts_only() -> None:
    income = PersonIncome(
        wages=1_000,
        state_pension=12_000,
        state_pension_tax_free=2_000,
        payouts_taxable=2_000,
        ertragsanteil_taxable=500,
    )
    # Gross wages. The 102 euros lower the state pension first.
    assert old_age_relief_base(income, CONFIG) == pytest.approx(3_000)
    # Without other pensions they lower the payouts.
    payouts = PersonIncome(payouts_taxable=2_000)
    assert old_age_relief_base(payouts, CONFIG) == pytest.approx(1_898)
    pensions = PersonIncome(state_pension=20_000, ertragsanteil_taxable=900)
    assert old_age_relief_base(pensions, CONFIG) == 0.0


@pytest.mark.spec("INC-17")
def test_relief_lowers_the_taxable_income() -> None:
    income = PersonIncome(
        state_pension=15_000, payouts_taxable=2_000, ertragsanteil_taxable=500
    )
    without = person_taxable_income(income, 1_000, CONFIG)
    assert without == pytest.approx(17_500 - 102 - 36 - 1_000)
    relieved = person_taxable_income(income, 1_000, CONFIG, relief_year=2026)
    assert without - relieved == pytest.approx(0.128 * 2_000)
