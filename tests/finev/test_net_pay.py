"""Tests for net and gross pay in :mod:`finev.net_pay`."""

from __future__ import annotations

import pytest

from finev.config import get_config
from finev.income_tax import deductible_contributions
from finev.models import FilingStatus
from finev.net_pay import (
    JobCircumstances,
    gross_monthly_pay,
    net_monthly_pay,
)
from finev.social_insurance import employee_contributions

CONFIG = get_config()
ALONE = JobCircumstances()
WITH_INCOME = JobCircumstances(other_taxable_income=40_000)
CASES = [
    JobCircumstances(
        other_taxable_income=other,
        status=status,
        childless=childless,
        pension_insured=insured,
        index=index,
    )
    for other in (-500, 0, 15_000, 70_000, 300_000)
    for status in FilingStatus
    for childless, insured, index in (
        (False, True, 1.0),
        (True, True, 1.6),
        (False, False, 1.0),
    )
]


@pytest.mark.spec("INC-15")
def test_net_pay_worked_by_hand() -> None:
    # Contributions 634.50 a month. Deductible per year: pension 3,348,
    # health 3,150 * 96 %, care 648 = 7,020. Taxable income
    # 36,000 - 1,230 - 7,020 = 27,750, z = 0.9951,
    # tax (173.10 * z + 2,397) * z + 1,034.87 = 3,591.53.
    assert net_monthly_pay(3_000, ALONE, CONFIG) == pytest.approx(
        3_000 - 634.50 - 3_591.53 / 12, abs=0.01
    )


@pytest.mark.spec("INC-15")
def test_other_income_raises_the_tax_on_the_job() -> None:
    # All of the job falls into the 42 percent zone with the full surcharge.
    job = JobCircumstances(other_taxable_income=150_000)
    taxed = (36_000 - 1_230 - 7_020) * 0.42 * 1.055
    assert net_monthly_pay(3_000, job, CONFIG) == pytest.approx(
        3_000 - 634.50 - taxed / 12
    )


@pytest.mark.spec("INC-15")
def test_left_over_deductions_lower_the_tax_on_the_job() -> None:
    job = JobCircumstances(other_taxable_income=-36)
    assert net_monthly_pay(3_000, job, CONFIG) > net_monthly_pay(
        3_000, ALONE, CONFIG
    )


@pytest.mark.spec("INC-11")
def test_mini_job_is_free_of_tax_for_the_employee() -> None:
    assert net_monthly_pay(603, WITH_INCOME, CONFIG) == pytest.approx(581.292)


@pytest.mark.spec("INC-15")
@pytest.mark.parametrize("job", CASES)
def test_net_to_gross_is_the_inverse_of_gross_to_net(
    job: JobCircumstances,
) -> None:
    for gross in (30, 174, 175, 603, 604, 900, 1_999, 2_000, 2_001, 12_000):
        net = net_monthly_pay(gross * job.index, job, CONFIG)
        result = gross_monthly_pay(net, job, CONFIG)
        assert net_monthly_pay(result, job, CONFIG) == pytest.approx(
            net, abs=1e-5
        )
        assert result <= gross * job.index + 1e-5


@pytest.mark.spec("INC-15")
@pytest.mark.parametrize("job", CASES)
def test_net_pay_rises_with_gross_pay_on_each_side_of_the_limit(
    job: JobCircumstances,
) -> None:
    for wages in (range(1, 604, 3), range(604, 12_000, 13)):
        nets = [net_monthly_pay(w * job.index, job, CONFIG) for w in wages]
        assert nets == sorted(nets)


@pytest.mark.spec("INC-15")
def test_net_pay_without_exact_gross_gets_the_next_higher_one() -> None:
    # Without other income no gross pay leaves between 581.29 and 603 euros.
    gross = gross_monthly_pay(590, ALONE, CONFIG)
    assert gross == pytest.approx(603.01)
    assert net_monthly_pay(gross, ALONE, CONFIG) > 590


@pytest.mark.spec("INC-15")
def test_mini_job_is_chosen_when_two_gross_pays_fit() -> None:
    # With other income a regular job just above the limit leaves less.
    regular = 650.0
    net = net_monthly_pay(regular, WITH_INCOME, CONFIG)
    assert net < net_monthly_pay(603, WITH_INCOME, CONFIG)
    gross = gross_monthly_pay(net, WITH_INCOME, CONFIG)
    assert gross < 603


@pytest.mark.spec("INC-15")
def test_every_net_pay_has_a_gross_pay_across_a_zone_limit() -> None:
    # The tariff falls by a fifth of a cent at 17,799 euros, so some net pays
    # lie in a tiny jump.
    low, high = 1_000.0, 4_000.0
    for _ in range(60):
        middle = (low + high) / 2
        annual = 12 * middle - 1_230
        paid = employee_contributions(middle, CONFIG).scaled(12)
        deductible = deductible_contributions(paid, CONFIG, sick_pay=True)
        if annual - deductible > 17_799:
            high = middle
        else:
            low = middle
    below = net_monthly_pay(low, ALONE, CONFIG)
    above = net_monthly_pay(high, ALONE, CONFIG)
    assert above - below > 0.0001
    gross = gross_monthly_pay((below + above) / 2, ALONE, CONFIG)
    assert gross == pytest.approx(high, abs=1e-5)


@pytest.mark.spec("INC-15")
def test_no_pay_gives_no_pay() -> None:
    assert net_monthly_pay(0, ALONE, CONFIG) == 0.0
    assert gross_monthly_pay(0, ALONE, CONFIG) == 0.0
    assert gross_monthly_pay(-10, ALONE, CONFIG) == 0.0
