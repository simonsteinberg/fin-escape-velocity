"""Golden (characterization) tests pinning forecast_wealth output.

These tests hash the full monthly forecast frame for representative scenarios so
that refactors of the engine can be proven behavior-preserving. If the engine's
numbers change intentionally, regenerate the expected signatures below.

They run without income tax and contributions, except for the last one. The
signature with a monthly bAV comes from the engine of version 0.11 with its tax
rates on pensions and payouts set to zero, so it proves that the calculated
charges changed nothing else. Those with an inheritance or a bAV at once were
renewed when one-time payments stopped paying the need of their month. The last
one comes from the engine before that change, so it proves that plans without a
one-time payment did not change.

All of them were renewed when interest on Cash became taxed. With
``_withhold_interest_tax`` switched off, the engine still gives the signatures
from before.
"""

from __future__ import annotations

import hashlib

import pandas as pd
import pytest

from finev.forecast import forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    InheritanceRelationship,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)

_no_charges = pytest.mark.usefixtures("no_charges")


def _signature(df: pd.DataFrame) -> tuple[str, int]:
    """Return a stable (hash, row-count) signature of a forecast frame.

    Floats are rounded to cents before hashing so the signature is robust to
    sub-cent floating-point noise but sensitive to any real change.
    """
    # Its definition changed: pensions and payouts now count before tax.
    rounded = df.drop(columns="net_cashflow")
    for column in rounded.select_dtypes("float").columns:
        rounded[column] = rounded[column].round(2)
    digest = hashlib.sha256(rounded.to_csv(index=False).encode()).hexdigest()
    return digest[:16], len(df)


@_no_charges
@pytest.mark.spec("FCST-05")
def test_golden_default_scenario() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=67, end_age=100)
    assets = [
        Asset(
            "ETF MSCI World",
            AssetType.ETF,
            100_000.0,
            monthly_contribution=500.0,
        ),
        Asset(
            "bAV",
            AssetType.BAV,
            20_000.0,
            monthly_contribution=100.0,
            bav_strategy=BAVStrategy.LUMP_SUM,
            bav_retirement_age=67,
        ),
        Asset("Daily account", AssetType.CASH, 50_000.0),
    ]
    result = forecast_wealth(
        profile, assets, WithdrawalPlan(monthly_withdrawal=3000.0)
    )
    assert _signature(result) == ("d91be53e13667c41", 721)


@_no_charges
def test_golden_bav_monthly_scenario() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=67, end_age=100)
    assets = [
        Asset("ETF", AssetType.ETF, 100_000.0, monthly_contribution=300.0),
        Asset(
            "bAV",
            AssetType.BAV,
            50_000.0,
            bav_strategy=BAVStrategy.MONTHLY,
            bav_retirement_age=67,
        ),
        Asset("Cash", AssetType.CASH, 20_000.0),
    ]
    result = forecast_wealth(
        profile, assets, WithdrawalPlan(monthly_withdrawal=2000.0)
    )
    assert _signature(result) == ("2c03bf4eba617720", 721)


@_no_charges
def test_golden_inheritance_and_pension_scenario() -> None:
    profile = UserProfile(current_age_years=40, retirement_age=67, end_age=100)
    assets = [
        Asset("ETF", AssetType.ETF, 80_000.0, monthly_contribution=400.0),
        Asset("Cash", AssetType.CASH, 30_000.0),
        Asset(
            "Erbe",
            AssetType.INHERITANCE,
            0.0,
            inheritance_gross_amount=600_000.0,
            inheritance_age=70,
            inheritance_relationship=InheritanceRelationship.KIND,
        ),
    ]
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=2500.0,
        state_pension=StatePension(
            current_monthly_amount=1200.0,
            monthly_growth_per_working_year=30.0,
            start_age=65,
        ),
    )
    result = forecast_wealth(profile, assets, withdrawal)
    assert _signature(result) == ("8ae4ae5e2492183e", 721)


@_no_charges
def test_golden_inactive_asset_and_fractional_start_age() -> None:
    profile = UserProfile(
        current_age_years=35,
        current_age_months=4,
        retirement_age=63,
        end_age=90,
    )
    assets = [
        Asset("ETF", AssetType.ETF, 50_000.0, monthly_contribution=600.0),
        Asset("ETF off", AssetType.ETF, 99_000.0, active=False),
        Asset("Cash", AssetType.CASH, 10_000.0),
        Asset(
            "bAV",
            AssetType.BAV,
            15_000.0,
            monthly_contribution=50.0,
            bav_strategy=BAVStrategy.LUMP_SUM,
            bav_retirement_age=63,
        ),
    ]
    result = forecast_wealth(
        profile, assets, WithdrawalPlan(monthly_withdrawal=1500.0)
    )
    assert _signature(result) == ("8f1070d2c362e5cb", 657)


@pytest.mark.spec("WDR-06", "WDR-10", "INC-18")
def test_golden_monthly_payouts_with_all_charges() -> None:
    profile = UserProfile(
        current_age_years=50,
        current_age_months=4,
        retirement_age=63,
        end_age=95,
        start_year=2026,
    )
    assets = [
        Asset("ETF", AssetType.ETF, 90_000.0, monthly_contribution=500.0),
        Asset("Cash", AssetType.CASH, 20_000.0),
        Asset(
            "bAV",
            AssetType.BAV,
            60_000.0,
            bav_strategy=BAVStrategy.MONTHLY,
            bav_retirement_age=65,
        ),
        Asset(
            "Depot",
            AssetType.ALTERSVORSORGEDEPOT,
            10_000.0,
            monthly_contribution=150.0,
            avd_payout_start_age=67,
        ),
        Asset(
            "Job",
            AssetType.PART_TIME_INCOME,
            0.0,
            job_gross_monthly_income=1_000.0,
            job_start_age=63,
            job_end_age=66,
        ),
    ]
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=2_500.0,
        state_pension=StatePension(
            current_monthly_amount=1_400.0, start_age=67
        ),
    )
    result = forecast_wealth(profile, assets, withdrawal)
    assert _signature(result) == ("f842c0c5c7ee9f79", 537)
