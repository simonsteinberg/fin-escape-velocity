"""Tests for the contributions in :mod:`finev.social_insurance`."""

from __future__ import annotations

from dataclasses import replace

import pytest

from finev.config import get_config
from finev.social_insurance import (
    employee_contributions,
    pensioner_contributions,
    transition_bases,
)

CONFIG = get_config()


@pytest.mark.spec("INC-10")
def test_employee_pays_half_of_every_rate() -> None:
    paid = employee_contributions(3_000, CONFIG)
    assert paid.pension == pytest.approx(279.00)  # 9.3 %
    assert paid.unemployment == pytest.approx(39.00)  # 1.3 %
    assert paid.health == pytest.approx(262.50)  # (14.6 % + 2.9 %) / 2
    assert paid.care == pytest.approx(54.00)  # 1.8 %
    assert paid.total == pytest.approx(634.50)


@pytest.mark.spec("INC-10")
def test_childless_employee_pays_the_whole_surcharge() -> None:
    paid = employee_contributions(3_000, CONFIG, childless=True)
    assert paid.care == pytest.approx(54.00 + 18.00)


@pytest.mark.spec("INC-10")
def test_contributions_stop_at_the_ceilings() -> None:
    paid = employee_contributions(20_000, CONFIG, childless=True)
    assert paid.pension == pytest.approx(785.85)  # 8,450 * 9.3 %
    assert paid.unemployment == pytest.approx(109.85)  # 8,450 * 1.3 %
    assert paid.health == pytest.approx(508.59375)  # 5,812.50 * 8.75 %
    assert paid.care == pytest.approx(139.50)  # 5,812.50 * 2.4 %


@pytest.mark.spec("INC-10")
def test_no_pension_contribution_after_the_retirement_age() -> None:
    paid = employee_contributions(3_000, CONFIG, pension_insured=False)
    assert paid.pension == paid.unemployment == 0.0
    assert paid.health == pytest.approx(253.50)  # (14.0 % + 2.9 %) / 2
    assert paid.care == pytest.approx(54.00)
    mini = employee_contributions(500, CONFIG, pension_insured=False)
    assert mini.total == 0.0


@pytest.mark.spec("INC-11")
@pytest.mark.parametrize(
    ("wage", "own_share"),
    [
        (603, 21.708),  # 3.6 %
        (175, 6.30),
        (100, 17.55),  # 175 * 18.6 % - 100 * 15 %
        (0, 0.0),
    ],
)
def test_mini_job_costs_only_the_own_pension_share(
    wage: float, own_share: float
) -> None:
    paid = employee_contributions(wage, CONFIG, childless=True)
    assert paid.pension == pytest.approx(own_share)
    assert paid.total == paid.pension


@pytest.mark.spec("INC-12")
@pytest.mark.parametrize(
    ("wage", "full_base", "own_base"),
    # Table of Deutsche Rentenversicherung for 2026.
    [
        (603.01, 399.14, 0.01),
        (700, 510.28, 138.87),
        (800, 624.88, 282.03),
        (1_000, 854.06, 568.36),
        (1_200, 1_083.25, 854.69),
        (1_400, 1_312.44, 1_141.02),
        (1_600, 1_541.63, 1_427.34),
        (1_800, 1_770.81, 1_713.67),
        (2_000, 2_000, 2_000),
    ],
)
def test_transition_bases_match_the_official_table(
    wage: float, full_base: float, own_base: float
) -> None:
    own, full = transition_bases(wage, CONFIG.sv)
    assert own == pytest.approx(own_base, abs=0.0051)
    assert full == pytest.approx(full_base, abs=0.0051)


@pytest.mark.spec("INC-12")
def test_transition_contributions_match_the_official_example() -> None:
    """Example 8 of the joint circular on the transition range for 2023."""
    sv = replace(
        CONFIG.sv,
        minijob_grenze_monat_euro=520.0,
        uebergangsbereich_faktor=0.6922,
        kranken_zusatzbeitragssatz=0.015,
        pflege_beitragssatz=0.0305,
        pflege_kinderlosenzuschlag=0.0035,
    )
    paid = employee_contributions(950, replace(CONFIG, sv=sv), childless=True)
    assert paid.health == pytest.approx(42.42 + 4.36, abs=0.01)
    assert paid.care == pytest.approx(8.86 + 2.93, abs=0.01)


@pytest.mark.spec("INC-13")
def test_pensioner_pays_half_the_health_rate_on_the_state_pension() -> None:
    paid = pensioner_contributions(1_500, 0, CONFIG)
    assert paid.health == pytest.approx(131.25)  # 8.75 %
    assert paid.care == pytest.approx(54.00)  # 3.6 %
    assert paid.pension == paid.unemployment == 0.0
    childless = pensioner_contributions(1_500, 0, CONFIG, childless=True)
    assert childless.care == pytest.approx(63.00)  # 4.2 %


@pytest.mark.spec("INC-14")
def test_occupational_pension_pays_the_full_rate() -> None:
    paid = pensioner_contributions(1_500, 600, CONFIG)
    # Health: 17.5 % of 600 - 197.75. Care: 3.6 % of the whole 600.
    assert paid.health == pytest.approx(131.25 + 70.39375)
    assert paid.care == pytest.approx(54.00 + 21.60)


@pytest.mark.spec("INC-14")
def test_small_occupational_pension_is_free() -> None:
    free = pensioner_contributions(1_500, 197.75, CONFIG)
    assert free == pensioner_contributions(1_500, 0, CONFIG)
    above = pensioner_contributions(1_500, 197.76, CONFIG)
    assert above.health == pytest.approx(free.health, abs=0.01)
    assert above.care - free.care == pytest.approx(7.12, abs=0.01)


@pytest.mark.spec("INC-14")
def test_pensions_share_one_ceiling() -> None:
    paid = pensioner_contributions(5_000, 3_000, CONFIG)
    assert paid.health == pytest.approx(5_000 * 0.0875 + 812.50 * 0.175)
    assert paid.care == pytest.approx(5_812.50 * 0.036)
    capped = pensioner_contributions(9_000, 0, CONFIG)
    assert capped.health == pytest.approx(5_812.50 * 0.0875)


@pytest.mark.spec("INC-14")
def test_allowance_is_deducted_before_the_ceiling() -> None:
    # Example 2 of the leaflet of Techniker Krankenkasse for 2026: health
    # 14.6 % and 2.69 % on 1,500 euros, care 4.2 %.
    sv = replace(CONFIG.sv, kranken_zusatzbeitragssatz=0.0269)
    config = replace(CONFIG, sv=sv)
    both = pensioner_contributions(4_312.50, 1_800, config, childless=True)
    state = pensioner_contributions(4_312.50, 0, config, childless=True)
    assert both.health - state.health == pytest.approx(219.00 + 40.35)
    assert both.care - state.care == pytest.approx(63.00)


@pytest.mark.spec("INC-16")
@pytest.mark.parametrize("amount", [100, 400, 1_500, 4_000, 9_000])
def test_index_scales_every_limit(amount: int) -> None:
    today = employee_contributions(amount, CONFIG, childless=True)
    later = employee_contributions(
        amount * 1.8, CONFIG, childless=True, index=1.8
    )
    assert later.total == pytest.approx(today.total * 1.8)
    today = pensioner_contributions(amount, amount / 2, CONFIG)
    later = pensioner_contributions(
        amount * 1.8, amount * 0.9, CONFIG, index=1.8
    )
    assert later.total == pytest.approx(today.total * 1.8)
