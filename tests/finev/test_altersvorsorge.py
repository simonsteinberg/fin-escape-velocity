"""Unit tests for the Altersvorsorgedepot rules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from finev.altersvorsorge import (
    DepotLedger,
    TaxSaving,
    contribution_stop,
    first_capped_year,
    first_year_support,
    grundzulage,
    kinderzulage,
    monthly_payout,
    tax_refund,
    yearly_subsidy,
)
from finev.config import CONFIG_PATH, get_config, load_config
from finev.models import Asset, AssetType

RULES = get_config().avd


def _flat(rate: float) -> TaxSaving:
    """Return the tax saving at one marginal rate."""
    return lambda deduction: rate * deduction


@pytest.mark.parametrize(
    ("contribution", "expected"),
    [
        (0, 0),
        (119, 0),
        (119.99, 0),
        (120, 60),
        (360, 180),
        (361, 180.25),
        (1_800, 540),
        (1_801, 540),
        (6_840, 540),
    ],
)
@pytest.mark.spec("AVD-03")
def test_grundzulage_tiers(contribution: float, expected: float) -> None:
    assert grundzulage(contribution, RULES) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("contribution", "children", "expected"),
    [
        (119, 2, 0),
        (120, 1, 120),
        (299, 1, 299),
        (300, 1, 300),
        (1_800, 1, 300),
        (1_800, 3, 900),
        (1_800, 0, 0),
    ],
)
@pytest.mark.spec("AVD-01")
def test_kinderzulage(
    contribution: float, children: int, expected: float
) -> None:
    assert kinderzulage(contribution, children, RULES) == pytest.approx(
        expected
    )


@pytest.mark.spec("AVD-03")
def test_tax_refund_matches_the_published_broker_example() -> None:
    # Scalable Capital: 1,800 EUR paid, 540 EUR allowance, 42% plus 5.5% Soli
    # gives "up to 497 EUR" back.
    refund = tax_refund(1_800, 540, _flat(0.42 * 1.055), RULES)

    assert refund == pytest.approx(496.854)
    assert round(refund) == 497


@pytest.mark.spec("AVD-01")
def test_tax_refund_is_never_negative_and_ignores_the_excess() -> None:
    assert tax_refund(1_800, 540, _flat(0.0), RULES) == 0
    assert tax_refund(1_800, 540, _flat(0.2), RULES) == 0
    assert tax_refund(6_840, 540, _flat(0.42), RULES) == pytest.approx(
        tax_refund(1_800, 540, _flat(0.42), RULES)
    )


def test_bonus_needs_the_minimum_and_stays_out_of_the_refund() -> None:
    def subsidy(paid: float, bonus: bool):
        return yearly_subsidy(
            paid,
            children=0,
            bonus_due=bonus,
            tax_saving=_flat(0.42),
            rules=RULES,
        )

    assert subsidy(119, True).bonus == 0
    assert subsidy(120, True).paid_into_depot == pytest.approx(260)
    # § 10a Abs. 1 Satz 6: the bonus does not enter the Günstigerprüfung.
    assert subsidy(1_800, True).tax_refund == pytest.approx(
        subsidy(1_800, False).tax_refund
    )


def _depot(**overrides: Any) -> Asset:
    return Asset(
        **(
            {
                "name": "AVD",
                "asset_type": AssetType.ALTERSVORSORGEDEPOT,
                "current_value": 0.0,
            }
            | overrides
        )
    )


@pytest.mark.spec("AVD-03")
def test_ledger_grants_the_bonus_once() -> None:
    ledger = DepotLedger.open_for(_depot())
    bonuses = []
    for _ in range(2):
        ledger.accept(1_800, 0, RULES)
        bonuses.append(
            ledger.settle_year(_depot(), 1_800, 24 * 12, _flat(0), RULES).bonus
        )
    assert bonuses == [200, 0]


@pytest.mark.spec("AVD-01")
def test_ledger_stops_at_the_contract_maximum() -> None:
    ledger = DepotLedger(bonus_open=False)

    assert ledger.accept(6_000, 0, RULES) == 6_000
    assert ledger.accept(1_000, 6_000, RULES) == pytest.approx(840)
    assert ledger.accept(1_000, 6_840, RULES) == 0


def test_ledger_separates_unsubsidised_capital() -> None:
    ledger = DepotLedger(bonus_open=False)
    ledger.accept(3_000, 0, RULES)
    assert ledger.unsubsidised_share == pytest.approx(1_200 / 3_000)

    ledger.settle_year(_depot(), 3_000, 40 * 12, _flat(0), RULES)
    assert ledger.unsubsidised_share == pytest.approx(1_200 / 3_540)

    # The balance doubles to 7,080: 2,400 unsubsidised with 1,200 paid in.
    taxable = ledger.taxable_part(7_080, 7_080, 12, RULES)
    assert taxable == pytest.approx(4_680 + 1_200 * 0.5)
    assert ledger.unsubsidised_paid_in == pytest.approx(0)


def test_gain_on_unsubsidised_capital_is_fully_taxed_before_12_years() -> None:
    def taxable(years: float) -> float:
        ledger = DepotLedger(
            bonus_open=False, unsubsidised_share=1.0, unsubsidised_paid_in=100
        )
        return ledger.taxable_part(150, 150, years, RULES)

    assert taxable(11.9) == pytest.approx(50)
    assert taxable(12) == pytest.approx(25)


def test_year_without_any_support_counts_as_unsubsidised() -> None:
    ledger = DepotLedger(bonus_open=False)
    ledger.accept(100, 0, RULES)
    subsidy = ledger.settle_year(
        _depot(avd_children=1), 100, 40 * 12, _flat(0), RULES
    )

    assert subsidy.paid_into_depot == 0
    assert ledger.unsubsidised_share == pytest.approx(1)
    assert ledger.taxable_part(100, 100, 12, RULES) == pytest.approx(0)


@pytest.mark.parametrize(
    ("monthly", "growth", "expected"),
    [
        (150, 0.0, None),
        (0, 0.05, None),
        (570, 0.0, None),
        (570, 0.02, 2),
        (600, 0.0, 1),
        # 500 * 1.05^2 = 551.25 and 500 * 1.05^3 = 578.81 exceeds 570.
        (500, 0.05, 4),
        # Would be reached in year 89, long after retirement.
        (100, 0.02, None),
    ],
)
def test_first_capped_year(
    monthly: float, growth: float, expected: int | None
) -> None:
    depot = _depot(
        monthly_contribution=monthly, monthly_contribution_growth_rate=growth
    )
    assert first_capped_year(depot, 52 * 12, 67 * 12, RULES) == expected


def test_first_capped_year_stops_at_the_payout_start() -> None:
    depot = _depot(
        monthly_contribution=500,
        monthly_contribution_growth_rate=0.05,
        avd_payout_start_age=65,
    )
    assert first_capped_year(depot, 60 * 12, 70 * 12, RULES) == 4
    # The fourth year has only eleven payments, which stay below the cap.
    assert first_capped_year(depot, 61 * 12, 70 * 12, RULES) is None


@pytest.mark.parametrize(
    ("on", "retirement", "stop", "payments"),
    [(False, 60, 60, 3), (True, 60, 67, 12), (True, 68, 67, 0)],
)
def test_contribution_stop_follows_the_switch(
    on: bool, retirement: int, stop: int, payments: int
) -> None:
    depot = _depot(
        monthly_contribution=150, avd_contribute_after_retirement=on
    )
    assert contribution_stop(depot, retirement * 12) == stop * 12
    # The first-year figures on the asset row use the same stop.
    paid, _ = first_year_support(
        depot, retirement * 12 - 4, retirement * 12, _flat(0), RULES
    )
    assert paid == 150 * payments


def test_monthly_payout_meets_the_legal_minimum() -> None:
    assert monthly_payout(21_600, 216) == pytest.approx(100)
    assert monthly_payout(21_600, 216) >= 0.8 * 21_600 / 216


def _config_with(tmp_path: Path, **overrides: object) -> Path:
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    raw.update(overrides)
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "overrides",
    [
        {"AVD_GRUNDZULAGE_STUFE_1_SATZ": 1.5},
        {"AVD_MINDESTEIGENBEITRAG_EURO": -1},
        {"AVD_GEFOERDERTER_HOECHSTBEITRAG_EURO": 300},
        {"AVD_HOECHSTEINZAHLUNG_EURO": 1_000},
        {"AVD_AUSZAHLUNGSBEGINN_MAX_ALTER": 64},
        {"AVD_AUSZAHLUNGSPLAN_ENDE_MIN_ALTER": 85.5},
    ],
)
@pytest.mark.spec("FCST-04")
def test_invalid_config_is_rejected(
    tmp_path: Path, overrides: dict[str, object]
) -> None:
    with pytest.raises(ValueError, match="AVD"):
        load_config(_config_with(tmp_path, **overrides))
