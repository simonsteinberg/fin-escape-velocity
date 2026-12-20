import random
from copy import deepcopy
from dataclasses import replace

import pandas as pd
import pytest

from finev import forecast
from finev.config import get_config
from finev.forecast import forecast_wealth
from finev.models import (
    DEFAULT_ANNUAL_GAIN_RATES,
    Asset,
    AssetType,
    BAVStrategy,
    InheritanceRelationship,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)


@pytest.mark.spec("FCST-01", "FCST-02", "FCST-06")
def test_default_rate_used_for_missing_rate() -> None:
    """Use the default annual rate when none is provided."""
    profile = UserProfile(current_age_years=30, retirement_age=30, end_age=31)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100.0,
        annual_gain_rate=None,
        monthly_contribution=0.0,
    )

    result = forecast_wealth(profile=profile, assets=[asset])

    default_rate = DEFAULT_ANNUAL_GAIN_RATES[AssetType.ETF]
    monthly_rate = (1 + default_rate) ** (1 / 12) - 1
    expected = 100.0 * (1 + monthly_rate)

    assert result.loc[0, "ETF"] == pytest.approx(100.0)
    assert result.loc[1, "ETF"] == pytest.approx(expected)


@pytest.mark.spec("CONT-01")
def test_contributions_applied_before_retirement() -> None:
    """Apply contributions before retirement and stop afterward."""
    profile = UserProfile(current_age_years=30, retirement_age=31, end_age=31)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100.0,
        annual_gain_rate=0.0,
        monthly_contribution=10.0,
    )

    result = forecast_wealth(profile=profile, assets=[asset])

    assert result.loc[1, "ETF"] == pytest.approx(110.0)
    assert result.loc[1, "net_cashflow"] == pytest.approx(10.0)


@pytest.mark.spec("CONT-01", "CONT-03")
def test_contribution_earns_the_gain_of_its_own_month() -> None:
    """Add the contribution first and let the whole balance grow after it."""
    profile = UserProfile(current_age_years=30, retirement_age=40, end_age=41)
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=1_000.0,
        annual_gain_rate=0.12,
        monthly_contribution=100.0,
    )

    result = forecast_wealth(profile, [cash])

    growth = 1.12 ** (1 / 12)
    first = (1_000.0 + 100.0) * growth
    assert result.loc[1, "Cash"] == pytest.approx(first)
    assert result.loc[2, "Cash"] == pytest.approx((first + 100.0) * growth)


@pytest.mark.spec("FCST-03", "FCST-07")
@pytest.mark.parametrize(
    "values",
    [{"current_value": 5_000.0}, {"monthly_contribution": 100.0}],
    ids=["balance", "contributions"],
)
def test_inactive_asset_is_left_out(values: dict[str, float]) -> None:
    """Count neither the balance nor the contributions of an inactive asset."""
    profile = UserProfile(current_age_years=30, retirement_age=40, end_age=41)
    cash = Asset("Cash", AssetType.CASH, 1_000.0, annual_gain_rate=0.0)
    off = replace(
        Asset("Off", AssetType.ETF, 0.0, annual_gain_rate=0.0, active=False),
        **values,
    )

    result = forecast_wealth(profile, [cash, off])

    assert (result["Off"] == 0.0).all()
    assert (result["total"] == 1_000.0).all()
    assert (result["net_cashflow"] == 0.0).all()


@pytest.mark.spec("FCST-07")
def test_inactive_asset_receives_no_transfer() -> None:
    """Move a bAV into the active ETF only and keep the inactive column."""
    profile = UserProfile(current_age_years=66, retirement_age=67, end_age=69)
    bav = Asset(
        "bAV",
        AssetType.BAV,
        12_000.0,
        bav_strategy=BAVStrategy.TRANSFER,
        bav_retirement_age=67,
        bav_transfer_etf_ratio=1.0,
    )
    etf = Asset("ETF", AssetType.ETF, 0.0)
    off = Asset("Off", AssetType.ETF, 0.0, active=False)

    result = forecast_wealth(profile, [bav, off, etf])

    assert result["ETF"].iloc[-1] > 0
    assert (result["Off"] == 0.0).all()
    pd.testing.assert_frame_equal(
        result.drop(columns="Off"), forecast_wealth(profile, [bav, etf])
    )


@pytest.mark.spec("WDR-01")
def test_withdrawal_proportional_after_retirement() -> None:
    """Withdraw proportionally across assets after retirement."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    assets = [
        Asset(
            name="Asset A",
            asset_type=AssetType.ETF,
            current_value=50.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
        Asset(
            name="Asset B",
            asset_type=AssetType.CASH,
            current_value=150.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=100.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    assert result.loc[1, "Asset A"] == pytest.approx(25.0)
    assert result.loc[1, "Asset B"] == pytest.approx(75.0)
    assert result.loc[1, "net_cashflow"] == pytest.approx(-100.0)


@pytest.mark.spec("WDR-01", "WDR-03", "DEBT-01")
def test_withdrawal_exceeding_total_goes_into_debt() -> None:
    """Drain balances to zero and book the unmet need as negative wealth."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
        debt_interest_rate=0.0,
    )
    assets = [
        Asset(
            name="Asset A",
            asset_type=AssetType.ETF,
            current_value=10.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
        Asset(
            name="Asset B",
            asset_type=AssetType.CASH,
            current_value=20.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=40.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    # Assets are exhausted, the 10 unmet need becomes debt, and the total goes
    # negative; net cashflow reflects the full 40 funded need.
    assert result.loc[1, "Asset A"] == pytest.approx(0.0)
    assert result.loc[1, "Asset B"] == pytest.approx(0.0)
    assert result.loc[1, "total"] == pytest.approx(-10.0)
    assert result.loc[1, "net_cashflow"] == pytest.approx(-40.0)


@pytest.mark.spec("DEBT-01", "WDR-03")
def test_debt_accrues_interest_each_month() -> None:
    """Negative wealth compounds at the configured annual debt interest rate."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=69,
        average_inflation_rate=0.0,
        debt_interest_rate=0.12,
    )
    # No assets to draw on, so the whole withdrawal is borrowed every month.
    assets = [
        Asset(
            name="Cash",
            asset_type=AssetType.CASH,
            current_value=0.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        )
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=100.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    monthly_rate = (1 + 0.12) ** (1 / 12) - 1
    # Month 1: borrow 100, then a month of interest.
    debt_month_1 = 100.0 * (1 + monthly_rate)
    # Month 2: prior debt plus another 100 borrowed, then interest again.
    debt_month_2 = (debt_month_1 + 100.0) * (1 + monthly_rate)
    assert result.loc[1, "total"] == pytest.approx(-debt_month_1)
    assert result.loc[2, "total"] == pytest.approx(-debt_month_2)


@pytest.mark.spec("DEBT-01")
def test_inheritance_repays_outstanding_debt() -> None:
    """Net inheritance proceeds pay down debt before being invested."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=69,
        average_inflation_rate=0.0,
        debt_interest_rate=0.0,
    )
    assets = [
        Asset(
            name="ETF",
            asset_type=AssetType.ETF,
            current_value=0.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
        # Kind Freibetrag is 400 000 €; 50 000 € is tax-free, received at 68.
        Asset(
            name="Estate",
            asset_type=AssetType.INHERITANCE,
            current_value=0.0,
            inheritance_gross_amount=50_000.0,
            inheritance_age=68,
            inheritance_relationship=InheritanceRelationship.KIND,
        ),
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=1_000.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    inheritance_month = (68 - 67) * 12
    # By the inheritance month, 11 prior months borrowed 1 000 each (11 000
    # debt). That month: inheritance repays the 11 000 and invests the rest in
    # ETF, then a further 1 000 is withdrawn from ETF — netting 38 000 in ETF
    # and no remaining debt.
    assert result.loc[inheritance_month, "ETF"] == pytest.approx(38_000.0)
    assert result.loc[inheritance_month, "total"] == pytest.approx(38_000.0)


@pytest.mark.spec("DEBT-02", "DEBT-03", "WDR-03")
def test_privatinsolvenz_floors_total_wealth() -> None:
    """Total wealth never falls below the configured insolvency floor."""
    floor = get_config().insolvency.schwelle_euro
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=100,
        average_inflation_rate=0.0,
        debt_interest_rate=0.08,
    )
    # No assets to draw on, so debt would grow far past the floor unchecked.
    assets = [
        Asset(
            name="Cash",
            asset_type=AssetType.CASH,
            current_value=0.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        )
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=3_000.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    assert (result["total"] >= -floor - 1e-6).all()
    assert result["total"].min() == pytest.approx(-floor)
    # Without any rescue, the forecast ends pinned at the floor.
    assert result["total"].iloc[-1] == pytest.approx(-floor)


@pytest.mark.spec("DEBT-02", "DEBT-03")
def test_insolvency_floor_leaves_out_an_investment_loan() -> None:
    """Cap the debt at the floor and subtract the running loan on top."""
    floor = get_config().insolvency.schwelle_euro
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=72,
        average_inflation_rate=0.0,
    )
    cash = Asset("Cash", AssetType.CASH, 0.0, annual_gain_rate=0.0)
    house = Asset(
        "House",
        AssetType.INVESTMENT,
        0.0,
        investment_kind=InvestmentKind.LONG_TERM,
        investment_amount=300_000.0,
        investment_age=68,
        investment_interest_rate=0.0,
        investment_monthly_payment=1_000.0,
    )

    result = forecast_wealth(
        profile, [cash, house], WithdrawalPlan(monthly_withdrawal=5_000.0)
    )

    # The loan starts in month 12, and 36 payments follow until month 48.
    loan = 300_000.0 - 36 * 1_000.0
    assert result.loc[48, "total"] == pytest.approx(-floor - loan)


@pytest.mark.spec("DEBT-02", "DEBT-03", "INH-01")
def test_inheritance_lets_forecast_escape_privatinsolvenz() -> None:
    """A later inheritance repays the capped debt and lifts wealth back green."""
    floor = get_config().insolvency.schwelle_euro
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=100,
        average_inflation_rate=0.0,
        debt_interest_rate=0.0,
    )
    assets = [
        Asset(
            name="Cash",
            asset_type=AssetType.CASH,
            current_value=0.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
        # Kind: gross 500 000, Freibetrag 400 000, taxable 100 000 @ 11% = 11 000
        # tax, so 489 000 net arrives at age 70.
        Asset(
            name="Estate",
            asset_type=AssetType.INHERITANCE,
            current_value=0.0,
            inheritance_gross_amount=500_000.0,
            inheritance_age=70,
            inheritance_relationship=InheritanceRelationship.KIND,
        ),
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=5_000.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    # Age 69: debt has been capped at the floor (Privatinsolvenz).
    assert result.loc[24, "total"] == pytest.approx(-floor)
    # Age 70: the 489 000 net inheritance repays the 100 000 capped debt and the
    # remaining 389 000 (less that month's 5 000 withdrawal) is invested — wealth
    # is firmly green again.
    inheritance_month = (70 - 67) * 12
    assert result.loc[inheritance_month, "total"] == pytest.approx(384_000.0)
    # End of life: spent down again and back at the floor, never below it.
    assert result.loc[396, "total"] == pytest.approx(-floor)
    assert (result["total"] >= -floor - 1e-6).all()


@pytest.mark.spec("WDR-04", "WDR-05")
def test_etf_withdrawal_is_inflated_before_the_gross_up() -> None:
    """Net the inflated target, although the tax allowance does not inflate."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=41,
        end_age=42,
        average_inflation_rate=0.12,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=200_000.0,
        initial_cost_basis=100_000.0,
        annual_gain_rate=0.0,
    )

    result = forecast_wealth(
        profile, [etf], WithdrawalPlan(monthly_withdrawal=10_000.0)
    )

    config = get_config()
    taxable_share = 0.5 * config.etf.taxable_share
    tax_rate = config.capital_gains_tax_rate
    allowance = config.etf.steuerfreibetrag_euro
    net = 10_000.0 * 1.12
    gross = (net - tax_rate * allowance) / (1 - tax_rate * taxable_share)
    assert result.loc[12, "ETF"] == pytest.approx(200_000.0 - gross)
    assert result.loc[12, "taxes"] == pytest.approx(gross - net)
    assert result.loc[12, "net_cashflow"] == pytest.approx(-net)


@pytest.mark.spec("WDR-02", "WDR-03")
def test_withdrawal_inflates_with_average_rate() -> None:
    """Increase withdrawal target using average inflation rate."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=41,
        end_age=42,
        average_inflation_rate=0.12,
    )
    asset = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=20_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=1_000.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    monthly_rate = (1 + 0.12) ** (1 / 12) - 1
    expected_first = 1_000.0 * (1 + monthly_rate) ** 12
    expected_next = 1_000.0 * (1 + monthly_rate) ** 13

    assert result.loc[12, "net_cashflow"] == pytest.approx(-expected_first)
    assert result.loc[13, "net_cashflow"] == pytest.approx(-expected_next)
    assert result.loc[12, "taxes"] == pytest.approx(0.0)


@pytest.mark.spec("TAX-01", "TAX-02")
def test_etf_withdrawal_uses_allowance_before_taxes() -> None:
    """Use the ETF allowance before applying taxes."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100_000.0,
        initial_cost_basis=60_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=1_000.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    expected_balance = 100_000.0 - 1_000.0

    assert result.loc[1, "ETF"] == pytest.approx(expected_balance)
    assert result.loc[1, "taxes"] == pytest.approx(0.0)
    assert result.loc[1, "net_cashflow"] == pytest.approx(-1_000.0)


@pytest.mark.spec("TAX-01", "TAX-02", "WDR-04")
def test_etf_withdrawal_applies_tax_on_gains() -> None:
    """Apply ETF taxes based on the gains portion of the withdrawal."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100_000.0,
        initial_cost_basis=60_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=20_000.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    config = get_config()
    gains_ratio = 0.4
    taxable_gains_ratio = gains_ratio * config.etf.taxable_share
    allowance = config.etf.steuerfreibetrag_euro
    tax_rate = config.capital_gains_tax_rate
    allowance_threshold = allowance / taxable_gains_ratio
    if withdrawal.monthly_withdrawal <= allowance_threshold:
        gross_withdrawal = withdrawal.monthly_withdrawal
    else:
        gross_withdrawal = (
            withdrawal.monthly_withdrawal - (tax_rate * allowance)
        ) / (1 - tax_rate * taxable_gains_ratio)
    taxable_gains = gross_withdrawal * taxable_gains_ratio
    taxable_after_allowance = max(taxable_gains - allowance, 0.0)
    expected_taxes = taxable_after_allowance * tax_rate
    expected_balance = 100_000.0 - gross_withdrawal

    assert result.loc[1, "ETF"] == pytest.approx(expected_balance)
    assert result.loc[1, "taxes"] == pytest.approx(expected_taxes)
    assert result.loc[1, "net_cashflow"] == pytest.approx(-20_000.0)


@pytest.mark.spec("TAX-02")
def test_non_etf_withdrawal_has_no_tax() -> None:
    """Do not apply taxes to non-ETF withdrawals."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=10_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=500.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    assert result.loc[1, "taxes"] == pytest.approx(0.0)
    assert result.loc[1, "net_cashflow"] == pytest.approx(-500.0)


@pytest.mark.spec("BAV-01", "BAV-02")
def test_bav_transfer_moves_balance_to_targets_and_taxes_gains() -> None:
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    assets = [
        Asset(
            name="bAV",
            asset_type=AssetType.BAV,
            current_value=100_000.0,
            initial_cost_basis=60_000.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
            bav_strategy=BAVStrategy.TRANSFER,
            bav_retirement_age=67,
            bav_transfer_etf_ratio=0.75,
        ),
        Asset(
            name="ETF",
            asset_type=AssetType.ETF,
            current_value=0.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
        Asset(
            name="Cash",
            asset_type=AssetType.CASH,
            current_value=0.0,
            annual_gain_rate=0.0,
            monthly_contribution=0.0,
        ),
    ]
    withdrawal = WithdrawalPlan(monthly_withdrawal=0.0)

    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )

    start_months = 67 * 12
    end_months = (67 + 1) * 12 - 1
    age_months = start_months + 1
    remaining_months = end_months - age_months + 1
    transfer_fraction = 1 / remaining_months

    config = get_config()
    gross_transfer = 100_000.0 * transfer_fraction
    gains = 40_000.0 * transfer_fraction
    expected_tax = gains * config.capital_gains_tax_rate
    expected_net = gross_transfer - expected_tax
    expected_etf = expected_net * 0.75
    expected_cash = expected_net * 0.25
    expected_bav = 100_000.0 - gross_transfer

    assert result.loc[1, "bAV"] == pytest.approx(expected_bav)
    assert result.loc[1, "ETF"] == pytest.approx(expected_etf)
    assert result.loc[1, "Cash"] == pytest.approx(expected_cash)
    assert result.loc[1, "taxes"] == pytest.approx(expected_tax)
    assert result.loc[1, "net_cashflow"] == pytest.approx(-expected_tax)


@pytest.mark.spec("BAV-02", "FCST-02", "FCST-06")
def test_bav_income_grows_before_withdraw_start_age() -> None:
    """bAV INCOME balance compounds at annual_gain_rate before bav_retirement_age."""
    profile = UserProfile(
        current_age_years=62,
        retirement_age=62,
        end_age=63,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="bAV",
        asset_type=AssetType.BAV,
        current_value=100_000.0,
        annual_gain_rate=0.12,
        monthly_contribution=0.0,
        bav_strategy=BAVStrategy.INCOME,
        bav_retirement_age=67,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=0.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    monthly_rate = (1 + 0.12) ** (1 / 12) - 1
    expected_balance = 100_000.0 * (1 + monthly_rate)

    # Balance must grow — income not yet active before withdraw start age
    assert result.loc[1, "bAV"] == pytest.approx(expected_balance)
    assert result.loc[1, "net_cashflow"] == pytest.approx(0.0)
    assert result.loc[1, "taxes"] == pytest.approx(0.0)


@pytest.mark.spec("BAV-01", "BAV-02")
def test_bav_income_pays_from_withdraw_start_age() -> None:
    """bAV INCOME pays monthly gains and freezes balance once withdraw start age is reached."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=62,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="bAV",
        asset_type=AssetType.BAV,
        current_value=100_000.0,
        annual_gain_rate=0.12,
        monthly_contribution=0.0,
        bav_strategy=BAVStrategy.INCOME,
        bav_retirement_age=67,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=0.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    config = get_config()
    monthly_rate = (1 + 0.12) ** (1 / 12) - 1
    expected_gain = 100_000.0 * monthly_rate
    expected_tax = expected_gain * config.capital_gains_tax_rate
    expected_net = expected_gain - expected_tax

    # Balance must stay flat — all gain paid as income
    assert result.loc[1, "bAV"] == pytest.approx(100_000.0)
    assert result.loc[1, "taxes"] == pytest.approx(expected_tax)
    assert result.loc[1, "net_cashflow"] == pytest.approx(expected_net)


@pytest.mark.spec("BAV-01", "BAV-02")
def test_bav_income_pays_monthly_gains_after_retirement() -> None:
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="bAV",
        asset_type=AssetType.BAV,
        current_value=120_000.0,
        annual_gain_rate=0.12,
        monthly_contribution=0.0,
        bav_strategy=BAVStrategy.INCOME,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=0.0)

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    config = get_config()
    monthly_rate = (1 + 0.12) ** (1 / 12) - 1
    expected_gain = 120_000.0 * monthly_rate
    expected_tax = expected_gain * config.capital_gains_tax_rate
    expected_net = expected_gain - expected_tax

    assert result.loc[1, "bAV"] == pytest.approx(120_000.0)
    assert result.loc[1, "taxes"] == pytest.approx(expected_tax)
    assert result.loc[1, "net_cashflow"] == pytest.approx(expected_net)


@pytest.mark.spec("PENS-01", "PENS-02", "PENS-03")
def test_state_pension_reduces_withdrawal_from_start_age() -> None:
    profile = UserProfile(
        current_age_years=40,
        retirement_age=42,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=2_000_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_000.0,
            monthly_growth_per_working_year=30.0,
            start_age=67,
            adjustment_rate=0.0,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    config = get_config()
    pre_start_month = (67 - 40) * 12 - 1
    start_month = (67 - 40) * 12
    expected_net_pension = (1_000.0 + 2 * 30.0) * (
        1 - config.drv.brutto_rente_steuersatz
    )
    expected_withdrawal = 3_000.0 - expected_net_pension

    assert result.loc[pre_start_month, "net_cashflow"] == pytest.approx(
        -3_000.0
    )
    assert result.loc[start_month, "net_cashflow"] == pytest.approx(
        -expected_withdrawal
    )


@pytest.mark.spec("PENS-01", "PENS-02")
def test_state_pension_applies_early_retirement_reduction() -> None:
    profile = UserProfile(
        current_age_years=60,
        retirement_age=60,
        end_age=66,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=500_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_000.0,
            monthly_growth_per_working_year=0.0,
            start_age=65,
            adjustment_rate=0.0,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    config = get_config()
    reduction_years = 67 - 65
    reduction_factor = 1 - (
        config.drv.rentenabschlag_pro_jahr * reduction_years
    )
    expected_net_pension = (
        1_000.0 * reduction_factor * (1 - config.drv.brutto_rente_steuersatz)
    )
    start_month = (65 - 60) * 12
    expected_withdrawal = 3_000.0 - expected_net_pension

    assert result.loc[start_month, "net_cashflow"] == pytest.approx(
        -expected_withdrawal
    )


@pytest.mark.spec("PENS-01", "PENS-03")
def test_state_pension_grows_with_adjustment_rate_not_inflation() -> None:
    """The pension grows at its own adjustment rate, independent of inflation.

    When the adjustment rate (1%) is below price inflation (2%), the pension
    grows slower than the inflation-indexed withdrawal target loses value, so
    the net withdrawal gap is wider than it would be if the pension tracked
    inflation.
    """
    profile = UserProfile(
        current_age_years=40,
        retirement_age=42,
        end_age=68,
        average_inflation_rate=0.02,
    )
    asset = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=2_000_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_000.0,
            monthly_growth_per_working_year=30.0,
            start_age=67,
            adjustment_rate=0.01,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[asset], withdrawal=withdrawal
    )

    config = get_config()
    tax_factor = 1 - config.drv.brutto_rente_steuersatz
    start_month = (67 - 40) * 12
    inflation_multiplier = ((1 + 0.02) ** (1 / 12)) ** start_month
    adjustment_multiplier = ((1 + 0.01) ** (1 / 12)) ** start_month
    accrued_pension = 1_000.0 + 2 * 30.0
    expected_target = 3_000.0 * inflation_multiplier
    expected_pension = accrued_pension * adjustment_multiplier * tax_factor
    expected_withdrawal = expected_target - expected_pension

    assert result.loc[start_month, "net_cashflow"] == pytest.approx(
        -expected_withdrawal
    )


def test_pre_retirement_state_pension_invested_in_highest_rate_etf() -> None:
    """Pension drawn while still working flows into the highest-rate ETF.

    With the pension starting before retirement, the gap-year pension income is
    invested in the ETF with the highest annual gain rate (not the lowest), and
    booked as positive net cashflow.
    """
    profile = UserProfile(
        current_age_years=60,
        retirement_age=65,
        end_age=66,
        average_inflation_rate=0.0,
    )
    etf_low = Asset(
        name="ETF_low",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    # ETF_high carries the higher rate, so it is the pension target.
    etf_high = Asset(
        name="ETF_high",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.05,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_000.0,
            monthly_growth_per_working_year=0.0,
            start_age=63,
            adjustment_rate=0.0,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[etf_low, etf_high], withdrawal=withdrawal
    )

    config = get_config()
    reduction_years = 67 - 63
    reduction_factor = 1 - (
        config.drv.rentenabschlag_pro_jahr * reduction_years
    )
    net_pension = (
        1_000.0 * reduction_factor * (1 - config.drv.brutto_rente_steuersatz)
    )
    pre_pension_month = (63 - 60) * 12 - 1
    gap_month = (63 - 60) * 12 + 1

    # Before the pension starts there is no inflow while still working.
    assert result.loc[pre_pension_month, "net_cashflow"] == pytest.approx(0.0)
    # During the gap the net pension is invested as positive net cashflow.
    assert result.loc[gap_month, "net_cashflow"] == pytest.approx(net_pension)
    # The high-rate ETF receives the money; the low-rate one stays empty.
    assert result.loc[gap_month, "ETF_high"] > 0.0
    assert result.loc[gap_month, "ETF_low"] == pytest.approx(0.0)


def test_pre_retirement_state_pension_falls_back_to_cash_without_etf() -> None:
    """With no ETF, the gap-year pension is invested in the highest-rate cash."""
    profile = UserProfile(
        current_age_years=60,
        retirement_age=65,
        end_age=66,
        average_inflation_rate=0.0,
    )
    cash_low = Asset(
        name="Cash_low",
        asset_type=AssetType.CASH,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    cash_high = Asset(
        name="Cash_high",
        asset_type=AssetType.CASH,
        current_value=0.0,
        annual_gain_rate=0.01,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_000.0,
            monthly_growth_per_working_year=0.0,
            start_age=63,
            adjustment_rate=0.0,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[cash_low, cash_high], withdrawal=withdrawal
    )

    config = get_config()
    reduction_years = 67 - 63
    reduction_factor = 1 - (
        config.drv.rentenabschlag_pro_jahr * reduction_years
    )
    net_pension = (
        1_000.0 * reduction_factor * (1 - config.drv.brutto_rente_steuersatz)
    )
    gap_month = (63 - 60) * 12 + 1

    assert result.loc[gap_month, "net_cashflow"] == pytest.approx(net_pension)
    assert result.loc[gap_month, "Cash_high"] > 0.0
    assert result.loc[gap_month, "Cash_low"] == pytest.approx(0.0)


@pytest.mark.spec("PENS-03")
def test_pre_retirement_state_pension_accrues_working_years_progressively() -> (
    None
):
    """During the gap the invested pension reflects years worked so far, not the
    full to-retirement accrual.

    The user works through the gap, so working-year growth must accrue month by
    month (capped at retirement) rather than crediting future working years up
    front.
    """
    profile = UserProfile(
        current_age_years=60,
        retirement_age=65,
        end_age=66,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_500.0,
            monthly_growth_per_working_year=30.0,
            start_age=63,
            adjustment_rate=0.0,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[etf], withdrawal=withdrawal
    )

    config = get_config()
    reduction_factor = 1 - config.drv.rentenabschlag_pro_jahr * (67 - 63)
    tax_factor = 1 - config.drv.brutto_rente_steuersatz

    def expected(worked_years: int) -> float:
        accrued = 1_500.0 + worked_years * 30.0
        return accrued * reduction_factor * tax_factor

    age63_month = (63 - 60) * 12  # exactly 3 years worked by age 63
    age64_month = (64 - 60) * 12  # exactly 4 years worked by age 64

    assert result.loc[age63_month, "net_cashflow"] == pytest.approx(
        expected(3)
    )
    assert result.loc[age64_month, "net_cashflow"] == pytest.approx(
        expected(4)
    )


def test_state_pension_starting_at_retirement_has_no_gap_injection() -> None:
    """When the pension starts at retirement, no pre-retirement inflow occurs."""
    profile = UserProfile(
        current_age_years=60,
        retirement_age=65,
        end_age=66,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    withdrawal = WithdrawalPlan(
        monthly_withdrawal=3_000.0,
        state_pension=StatePension(
            current_monthly_amount=1_000.0,
            start_age=65,
        ),
    )

    result = forecast_wealth(
        profile=profile, assets=[etf], withdrawal=withdrawal
    )

    working_month = (65 - 60) * 12 - 1
    assert result.loc[working_month, "net_cashflow"] == pytest.approx(0.0)
    assert result.loc[working_month, "ETF"] == pytest.approx(0.0)


# ── Inheritance tests ─────────────────────────────────────────────────────────


@pytest.mark.spec("INH-01", "INH-02")
def test_inheritance_below_freibetrag_is_tax_free() -> None:
    """Net inheritance equals gross when amount is within the Freibetrag."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    # Kind Freibetrag is 400 000 €; 100 000 € is fully below it.
    inheritance = Asset(
        name="Inheritance",
        asset_type=AssetType.INHERITANCE,
        current_value=0.0,
        inheritance_gross_amount=100_000.0,
        inheritance_age=50,
        inheritance_relationship=InheritanceRelationship.KIND,
    )
    result = forecast_wealth(profile=profile, assets=[etf, inheritance])

    injection_month = (50 - 40) * 12
    assert result.loc[injection_month, "ETF"] == pytest.approx(100_000.0)
    assert result.loc[injection_month, "taxes"] == pytest.approx(0.0)
    assert result.loc[injection_month, "net_cashflow"] == pytest.approx(
        100_000.0
    )
    # INHERITANCE asset has no balance column in output
    assert "Inheritance" not in result.columns


@pytest.mark.spec("INH-01", "INH-02")
def test_inheritance_above_freibetrag_applies_correct_rate() -> None:
    """Tax is applied to the taxable portion above the Freibetrag."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    # Kind Freibetrag = 400 000 €; gross = 500 000 €; taxable = 100 000 €.
    # 100 000 € falls in the "bis 300 000" bracket -> 11% rate.
    gross = 500_000.0
    freibetrag = 400_000.0
    taxable = gross - freibetrag
    expected_tax = taxable * 0.11
    inheritance = Asset(
        name="Erbschaft",
        asset_type=AssetType.INHERITANCE,
        current_value=0.0,
        inheritance_gross_amount=gross,
        inheritance_age=55,
        inheritance_relationship=InheritanceRelationship.KIND,
    )
    result = forecast_wealth(profile=profile, assets=[etf, inheritance])

    injection_month = (55 - 40) * 12
    assert result.loc[injection_month, "taxes"] == pytest.approx(expected_tax)
    assert result.loc[injection_month, "ETF"] == pytest.approx(
        gross - expected_tax
    )


@pytest.mark.spec("INH-01", "INH-02")
def test_inheritance_klasse_iii_applies_higher_rate() -> None:
    """Klasse III applies a higher rate than Klasse I for the same gross amount."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    # Klasse III Freibetrag = 20 000 €; gross = 100 000 €; taxable = 80 000 €.
    # 80 000 € is in "bis 300 000" bracket -> 30% for Klasse III.
    gross = 100_000.0
    freibetrag_iii = 20_000.0
    taxable = gross - freibetrag_iii
    expected_tax = taxable * 0.30
    inheritance = Asset(
        name="Erbschaft",
        asset_type=AssetType.INHERITANCE,
        current_value=0.0,
        inheritance_gross_amount=gross,
        inheritance_age=55,
        inheritance_relationship=InheritanceRelationship.KLASSE_III,
    )
    result = forecast_wealth(profile=profile, assets=[etf, inheritance])

    injection_month = (55 - 40) * 12
    assert result.loc[injection_month, "taxes"] == pytest.approx(expected_tax)


@pytest.mark.spec("INH-02", "FCST-03")
def test_inactive_inheritance_is_not_injected() -> None:
    """An inactive inheritance asset contributes nothing to the portfolio."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=1_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    inheritance = Asset(
        name="Erbschaft",
        asset_type=AssetType.INHERITANCE,
        current_value=0.0,
        active=False,
        inheritance_gross_amount=500_000.0,
        inheritance_age=50,
        inheritance_relationship=InheritanceRelationship.KIND,
    )
    result = forecast_wealth(profile=profile, assets=[etf, inheritance])

    injection_month = (50 - 40) * 12
    assert result.loc[injection_month, "ETF"] == pytest.approx(1_000.0)
    assert result.loc[injection_month, "taxes"] == pytest.approx(0.0)


# ── VBLklassik tests ──────────────────────────────────────────────────────────


def _vbl_setup(
    *,
    vbl_monthly_pension: float = 1_000.0,
    vbl_monthly_growth_per_working_year: float = 0.0,
    vbl_start_age: int = 67,
    vbl_tax_rate: float | None = None,
    retirement_age: int = 42,
    average_inflation_rate: float = 0.0,
) -> tuple[UserProfile, list[Asset], WithdrawalPlan]:
    """Build a Cash + VBLklassik scenario with a large cash buffer."""
    profile = UserProfile(
        current_age_years=40,
        retirement_age=retirement_age,
        end_age=68,
        average_inflation_rate=average_inflation_rate,
    )
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=2_000_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    vbl = Asset(
        name="VBL",
        asset_type=AssetType.VBL_KLASSIK,
        current_value=0.0,
        vbl_monthly_pension=vbl_monthly_pension,
        vbl_monthly_growth_per_working_year=vbl_monthly_growth_per_working_year,
        vbl_start_age=vbl_start_age,
        vbl_tax_rate=vbl_tax_rate,
    )
    return profile, [cash, vbl], WithdrawalPlan(monthly_withdrawal=3_000.0)


@pytest.mark.spec("VBL-01", "VBL-02")
def test_vbl_holds_no_balance_column() -> None:
    """A VBLklassik asset is income-only and produces no balance column."""
    profile, assets, withdrawal = _vbl_setup()
    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )
    assert "VBL" not in result.columns
    assert "Cash" in result.columns


@pytest.mark.spec("VBL-01", "VBL-02")
def test_vbl_reduces_withdrawal_from_start_age_income_taxed() -> None:
    """VBL pays from its start age, income-taxed, offsetting withdrawals."""
    profile, assets, withdrawal = _vbl_setup(vbl_monthly_pension=1_000.0)
    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )
    config = get_config()
    pre_start = (67 - 40) * 12 - 1
    start = (67 - 40) * 12
    net_pension = 1_000.0 * (1 - config.vbl.brutto_rente_steuersatz)
    assert result.loc[pre_start, "net_cashflow"] == pytest.approx(-3_000.0)
    assert result.loc[start, "net_cashflow"] == pytest.approx(
        -(3_000.0 - net_pension)
    )


@pytest.mark.spec("VBL-01", "VBL-02")
def test_vbl_still_working_growth_accrues_over_working_years() -> None:
    """Growth-per-working-year adds to the pension over the working window."""
    # 2 working years (age 40 -> retirement 42) at €4 extra per year.
    profile, assets, withdrawal = _vbl_setup(
        vbl_monthly_pension=1_000.0,
        vbl_monthly_growth_per_working_year=4.0,
        retirement_age=42,
    )
    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )
    config = get_config()
    start = (67 - 40) * 12
    accrued_gross = 1_000.0 + 2 * 4.0
    net_pension = accrued_gross * (1 - config.vbl.brutto_rente_steuersatz)
    assert result.loc[start, "net_cashflow"] == pytest.approx(
        -(3_000.0 - net_pension)
    )


@pytest.mark.spec("VBL-01", "VBL-02")
def test_vbl_is_not_inflation_compensated() -> None:
    """Unlike the DRV pension, the VBL pension stays nominal under inflation."""
    profile, assets, withdrawal = _vbl_setup(
        vbl_monthly_pension=1_000.0, average_inflation_rate=0.02
    )
    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )
    config = get_config()
    start = (67 - 40) * 12
    monthly_rate = (1 + 0.02) ** (1 / 12) - 1
    inflation_multiplier = (1 + monthly_rate) ** start
    # The withdrawal target inflates; the VBL pension does not.
    net_pension = 1_000.0 * (1 - config.vbl.brutto_rente_steuersatz)
    expected = 3_000.0 * inflation_multiplier - net_pension
    assert result.loc[start, "net_cashflow"] == pytest.approx(-expected)


@pytest.mark.spec("VBL-02")
def test_vbl_does_not_offset_before_start_age() -> None:
    """A VBL start age after retirement leaves early withdrawals unoffset."""
    profile, assets, withdrawal = _vbl_setup(vbl_start_age=67)
    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )
    # Retirement at 42, VBL starts at 67: the year before VBL is unoffset.
    just_before_vbl = (67 - 40) * 12 - 1
    assert result.loc[just_before_vbl, "net_cashflow"] == pytest.approx(
        -3_000.0
    )


def test_vbl_per_asset_tax_rate_override() -> None:
    """A VBL asset's own tax rate overrides the configured default."""
    profile, assets, withdrawal = _vbl_setup(
        vbl_monthly_pension=1_000.0, vbl_tax_rate=0.0
    )
    result = forecast_wealth(
        profile=profile, assets=assets, withdrawal=withdrawal
    )
    start = (67 - 40) * 12
    # Tax rate 0 -> full €1 000 gross offsets the €3 000 target.
    assert result.loc[start, "net_cashflow"] == pytest.approx(-2_000.0)


def test_pre_retirement_vbl_pension_invested_in_highest_rate_etf() -> None:
    """VBL pension drawn while still working flows into the highest-rate ETF."""
    profile = UserProfile(
        current_age_years=60,
        retirement_age=65,
        end_age=66,
        average_inflation_rate=0.0,
    )
    etf_low = Asset(
        name="ETF_low",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    etf_high = Asset(
        name="ETF_high",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.05,
        monthly_contribution=0.0,
    )
    vbl = Asset(
        name="VBL",
        asset_type=AssetType.VBL_KLASSIK,
        current_value=0.0,
        vbl_monthly_pension=1_000.0,
        vbl_start_age=63,
        vbl_tax_rate=0.0,
    )
    withdrawal = WithdrawalPlan(monthly_withdrawal=3_000.0)

    result = forecast_wealth(
        profile=profile,
        assets=[etf_low, etf_high, vbl],
        withdrawal=withdrawal,
    )

    pre_pension_month = (63 - 60) * 12 - 1
    gap_month = (63 - 60) * 12 + 1

    # Tax rate 0 -> the full €1 000 gross VBL pension is invested each gap month.
    assert result.loc[pre_pension_month, "net_cashflow"] == pytest.approx(0.0)
    assert result.loc[gap_month, "net_cashflow"] == pytest.approx(1_000.0)
    assert result.loc[gap_month, "ETF_high"] > 0.0
    assert result.loc[gap_month, "ETF_low"] == pytest.approx(0.0)


@pytest.mark.spec("CONT-02", "CONT-04")
def test_contribution_adaption_steps_once_per_year() -> None:
    """Adapt the monthly contribution at each forecast anniversary."""
    profile = UserProfile(current_age_years=30, retirement_age=33, end_age=33)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=100.0,
        monthly_contribution_growth_rate=0.10,
    )

    result = forecast_wealth(profile=profile, assets=[asset])

    # The step lands on each anniversary of the forecast start (months 12, 24),
    # like the birthday-aligned sampling of the yearly view.
    assert result.loc[1, "net_cashflow"] == pytest.approx(100.0)
    assert result.loc[11, "net_cashflow"] == pytest.approx(100.0)
    assert result.loc[12, "net_cashflow"] == pytest.approx(110.0)
    assert result.loc[23, "net_cashflow"] == pytest.approx(110.0)
    assert result.loc[24, "net_cashflow"] == pytest.approx(121.0)
    # Balance is the sum of the yearly tranches (no growth); month 36 is the
    # retirement month, which pays no contribution.
    expected = 11 * 100.0 + 12 * 110.0 + 12 * 121.0
    assert result.loc[36, "ETF"] == pytest.approx(expected)


@pytest.mark.spec("CONT-02", "CONT-04")
def test_contribution_adaption_defaults_to_flat_contribution() -> None:
    """Leave contributions unchanged when no adaption is configured."""
    profile = UserProfile(current_age_years=30, retirement_age=32, end_age=32)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=100.0,
    )

    result = forecast_wealth(profile=profile, assets=[asset])

    assert result.loc[13, "net_cashflow"] == pytest.approx(100.0)
    # 23 contributions: month 24 is the retirement month.
    assert result.loc[24, "ETF"] == pytest.approx(2_300.0)


@pytest.mark.spec("CONT-02", "CONT-04")
def test_negative_contribution_adaption_shrinks_contribution() -> None:
    """Shrink the contribution yearly for a negative adaption rate."""
    profile = UserProfile(current_age_years=30, retirement_age=32, end_age=32)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=100.0,
        monthly_contribution_growth_rate=-0.25,
    )

    result = forecast_wealth(profile=profile, assets=[asset])

    assert result.loc[1, "net_cashflow"] == pytest.approx(100.0)
    assert result.loc[12, "net_cashflow"] == pytest.approx(75.0)


@pytest.mark.spec("CONT-02", "CONT-04")
def test_contribution_never_turns_negative_before_retirement() -> None:
    """Never pay out of an asset via a shrinking contribution."""
    profile = UserProfile(current_age_years=30, retirement_age=60, end_age=60)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=1_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=100.0,
        # Just above the -100% floor: the contribution decays fast but the
        # payment itself must stay a payment in every pre-retirement month.
        monthly_contribution_growth_rate=-0.999,
    )

    result = forecast_wealth(profile=profile, assets=[asset])

    pre_retirement = result[result["month_index"] > 0]
    assert (pre_retirement["net_cashflow"] >= 0).all()
    assert result["ETF"].is_monotonic_increasing


@pytest.mark.spec("CONT-01", "CONT-03")
def test_contribution_adaption_stops_at_retirement() -> None:
    """Stop adapted contributions at retirement like flat ones."""
    profile = UserProfile(current_age_years=30, retirement_age=31, end_age=32)
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=100.0,
        monthly_contribution_growth_rate=0.5,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[asset],
        withdrawal=WithdrawalPlan(monthly_withdrawal=0.0),
    )

    # 11 contributions at the base amount, then retirement stops them: the
    # adaption never turns into a post-retirement cashflow.
    assert result.loc[12, "ETF"] == pytest.approx(1_100.0)
    assert result.loc[24, "ETF"] == pytest.approx(1_100.0)


@pytest.mark.spec("INV-01", "INV-02")
def test_one_time_investment_draws_from_assets_once() -> None:
    """Pay a one-time purchase from the assets in its month only."""
    profile = UserProfile(current_age_years=50, retirement_age=60, end_age=61)
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=50_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    car = Asset(
        name="Car",
        asset_type=AssetType.INVESTMENT,
        current_value=0.0,
        investment_kind=InvestmentKind.ONE_TIME,
        investment_amount=10_000.0,
        investment_age=55,
    )

    result = forecast_wealth(profile=profile, assets=[cash, car])

    purchase_month = (55 - 50) * 12
    assert result.loc[purchase_month - 1, "Cash"] == pytest.approx(50_000.0)
    assert result.loc[purchase_month, "Cash"] == pytest.approx(40_000.0)
    assert result.loc[purchase_month, "net_cashflow"] == pytest.approx(
        -10_000.0
    )
    assert result.loc[purchase_month + 1, "Cash"] == pytest.approx(40_000.0)
    # The purchase holds no balance of its own, so it gets no column.
    assert "Car" not in result.columns


@pytest.mark.spec("INV-01", "INV-02")
def test_one_time_investment_beyond_assets_becomes_debt() -> None:
    """Borrow the part of a purchase the assets cannot cover."""
    profile = UserProfile(
        current_age_years=50,
        retirement_age=60,
        end_age=61,
        debt_interest_rate=0.0,
    )
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=1_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    boat = Asset(
        name="Boat",
        asset_type=AssetType.INVESTMENT,
        current_value=0.0,
        investment_amount=5_000.0,
        investment_age=51,
    )

    result = forecast_wealth(profile=profile, assets=[cash, boat])

    purchase_month = 12
    assert result.loc[purchase_month, "Cash"] == pytest.approx(0.0)
    assert result.loc[purchase_month, "total"] == pytest.approx(-4_000.0)


@pytest.mark.spec("INV-01", "INV-02")
def test_financed_investment_amortizes_and_stops() -> None:
    """Draw the loan, service it monthly, and stop once it is repaid."""
    profile = UserProfile(current_age_years=50, retirement_age=60, end_age=61)
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=100_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    house = Asset(
        name="House",
        asset_type=AssetType.INVESTMENT,
        current_value=0.0,
        investment_kind=InvestmentKind.LONG_TERM,
        investment_amount=10_000.0,
        investment_age=51,
        investment_interest_rate=0.0,
        investment_monthly_payment=1_000.0,
    )

    result = forecast_wealth(profile=profile, assets=[cash, house])

    purchase_month = 12
    # Taking on the loan costs wealth immediately; no cash moves that month.
    assert result.loc[purchase_month, "Cash"] == pytest.approx(100_000.0)
    assert result.loc[purchase_month, "total"] == pytest.approx(90_000.0)
    # Interest-free: each payment moves 1 000 from cash into the loan, so the
    # total is flat while the loan runs down.
    assert result.loc[purchase_month + 1, "Cash"] == pytest.approx(99_000.0)
    assert result.loc[purchase_month + 1, "total"] == pytest.approx(90_000.0)
    # Ten payments repay the loan; nothing is drawn afterwards.
    assert result.loc[purchase_month + 10, "Cash"] == pytest.approx(90_000.0)
    assert result.loc[purchase_month + 10, "total"] == pytest.approx(90_000.0)
    assert result.loc[purchase_month + 20, "Cash"] == pytest.approx(90_000.0)


@pytest.mark.spec("INV-01", "INV-02")
def test_financed_investment_interest_costs_wealth() -> None:
    """Charge interest on the outstanding loan balance."""
    profile = UserProfile(current_age_years=50, retirement_age=60, end_age=61)
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=100_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    house = Asset(
        name="House",
        asset_type=AssetType.INVESTMENT,
        current_value=0.0,
        investment_kind=InvestmentKind.LONG_TERM,
        investment_amount=10_000.0,
        investment_age=51,
        investment_interest_rate=0.03,
        investment_monthly_payment=1_000.0,
    )

    result = forecast_wealth(profile=profile, assets=[cash, house])

    purchase_month = 12
    monthly_rate = (1.03) ** (1 / 12) - 1
    outstanding = 10_000.0 * (1 + monthly_rate) - 1_000.0
    # Wealth after the first payment is cash minus the outstanding loan: the
    # interest is the real cost of financing.
    assert result.loc[purchase_month + 1, "total"] == pytest.approx(
        99_000.0 - outstanding
    )
    assert (
        result.loc[purchase_month + 1, "total"]
        < result.loc[purchase_month, "total"]
    )


@pytest.mark.spec("INV-02", "FCST-03")
def test_investment_ignored_when_inactive() -> None:
    """Skip a deactivated purchase entirely."""
    profile = UserProfile(current_age_years=50, retirement_age=60, end_age=61)
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=50_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    car = Asset(
        name="Car",
        asset_type=AssetType.INVESTMENT,
        current_value=0.0,
        investment_amount=10_000.0,
        investment_age=55,
        active=False,
    )

    result = forecast_wealth(profile=profile, assets=[cash, car])

    assert result.loc[(55 - 50) * 12, "Cash"] == pytest.approx(50_000.0)


@pytest.mark.spec("INV-02")
def test_financed_investment_payment_continues_after_retirement() -> None:
    """Keep servicing a loan that outlives the retirement date."""
    profile = UserProfile(current_age_years=60, retirement_age=62, end_age=63)
    cash = Asset(
        name="Cash",
        asset_type=AssetType.CASH,
        current_value=100_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    house = Asset(
        name="House",
        asset_type=AssetType.INVESTMENT,
        current_value=0.0,
        investment_kind=InvestmentKind.LONG_TERM,
        investment_amount=12_000.0,
        investment_age=61,
        investment_interest_rate=0.0,
        investment_monthly_payment=500.0,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[cash, house],
        withdrawal=WithdrawalPlan(monthly_withdrawal=0.0),
    )

    retirement_month = 24
    # Twelve payments before retirement, and the rest drawn afterwards.
    assert result.loc[retirement_month, "Cash"] == pytest.approx(
        100_000.0 - 12 * 500.0
    )
    assert result.loc[retirement_month + 12, "Cash"] == pytest.approx(
        100_000.0 - 24 * 500.0
    )


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_is_never_withdrawn_from() -> None:
    """Draw retirement withdrawals from the ETF and leave the buffer alone."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=20_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=1_000.0),
    )

    assert result.loc[1, "Notgroschen"] == pytest.approx(20_000.0)
    assert result.loc[12, "Notgroschen"] == pytest.approx(20_000.0)
    assert result.loc[1, "ETF"] == pytest.approx(99_000.0)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_survives_exhausted_assets_as_debt() -> None:
    """Borrow rather than raid the buffer once the other assets run out."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
        debt_interest_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=1_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=20_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=1_000.0),
    )

    assert result.loc[2, "ETF"] == pytest.approx(0.0)
    assert result.loc[2, "Notgroschen"] == pytest.approx(20_000.0)
    # The buffer is intact, so the second month's need turns into debt.
    assert result.loc[2, "total"] == pytest.approx(19_000.0)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_topup_holds_its_real_value() -> None:
    """Top the buffer up out of the other assets at the configured rate."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=20_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.02,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=0.0),
    )

    monthly_inflation = 1.02 ** (1 / 12) - 1
    expected = 20_000.0 * (1 + monthly_inflation)
    assert result.loc[1, "Notgroschen"] == pytest.approx(expected)
    # The top-up is funded from the ETF, not created out of nothing.
    assert result.loc[1, "ETF"] == pytest.approx(
        100_000.0 - (expected - 20_000.0)
    )
    assert result.loc[1, "total"] == pytest.approx(120_000.0)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_topup_skipped_without_the_tick_box() -> None:
    """Leave the buffer flat unless the adaption is explicitly kept on."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=100_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=20_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
        # A rate is configured, but the adaption is not kept: nothing happens.
        notgroschen_inflation_rate=0.02,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=0.0),
    )

    assert result.loc[1, "Notgroschen"] == pytest.approx(20_000.0)
    assert result.loc[1, "ETF"] == pytest.approx(100_000.0)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_topup_skipped_when_unaffordable() -> None:
    """Never borrow to top the buffer up."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
        debt_interest_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=20_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.02,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=0.0),
    )

    assert result.loc[1, "Notgroschen"] == pytest.approx(20_000.0)
    assert result.loc[1, "total"] == pytest.approx(20_000.0)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_takes_contributions_before_retirement() -> None:
    """Pay into the buffer normally while still working."""
    profile = UserProfile(
        current_age_years=60,
        retirement_age=61,
        end_age=62,
        average_inflation_rate=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=1_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=100.0,
        notgroschen=True,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=0.0),
    )

    assert result.loc[12, "Notgroschen"] == pytest.approx(1_000.0 + 11 * 100.0)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_is_not_a_bav_transfer_target() -> None:
    """Refuse to park a bAV transfer in the untouchable buffer."""
    profile = UserProfile(current_age_years=60, retirement_age=67, end_age=68)
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=1_000.0,
        monthly_contribution=0.0,
    )
    bav = Asset(
        name="bAV",
        asset_type=AssetType.BAV,
        current_value=10_000.0,
        monthly_contribution=0.0,
        bav_strategy=BAVStrategy.TRANSFER,
        bav_retirement_age=67,
        bav_transfer_etf_ratio=0.5,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=5_000.0,
        monthly_contribution=0.0,
        notgroschen=True,
    )

    with pytest.raises(
        ValueError, match="bAV transfer requires at least one Cash asset"
    ):
        forecast_wealth(profile=profile, assets=[etf, bav, buffer_])


@pytest.mark.spec("NOTG-03")
def test_notgroschen_topup_is_not_counted_as_spending() -> None:
    """Book the buffer top-up as a transfer, not as money spent."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=500_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=15_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.02,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=1_000.0),
    )

    top_up = result.loc[1, "Notgroschen"] - 15_000.0
    assert top_up > 0
    # The ETF funds the spending *and* the top-up ...
    assert result.loc[1, "ETF"] == pytest.approx(500_000.0 - 1_000.0 - top_up)
    # ... but only the spending left the portfolio, so that is all the net
    # cashflow reports, and total wealth falls by that alone.
    assert result.loc[1, "net_cashflow"] == pytest.approx(-1_000.0)
    assert result.loc[1, "total"] == pytest.approx(514_000.0)


@pytest.mark.spec("NOTG-03")
def test_notgroschen_topup_reports_only_its_tax_as_a_cost() -> None:
    """Charge ETF capital-gains tax on the top-up draw, and nothing else."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        # Fully unrealized gains, so every euro drawn is taxable.
        current_value=500_000.0,
        initial_cost_basis=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=15_000.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=0.02,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf, buffer_],
        withdrawal=WithdrawalPlan(monthly_withdrawal=1_000.0),
    )

    # Month 1's gains still fit inside the annual allowance; by month 3 the
    # draw is taxed. Spending stays the only cashflow either way, while the tax
    # shows up in the tax column and in a total that falls by more than the
    # spending.
    assert result.loc[1, "taxes"] == pytest.approx(0.0)
    assert result.loc[3, "taxes"] > 0
    assert result.loc[3, "net_cashflow"] == pytest.approx(-1_000.0)
    assert result.loc[3, "total"] < 500_000.0 + 15_000.0 - 3 * 1_000.0


# A 200,000 EUR buffer topped up by exactly 1% a month needs 2,000 EUR net.
# Every euro in the ETFs below is a gain, 70% of it is taxable, the yearly
# allowance is 1,000 EUR and the tax rate is 26.375%.
@pytest.mark.spec("NOTG-01", "NOTG-02", "NOTG-03")
@pytest.mark.parametrize(
    ("etf_values", "cash_value", "gross"),
    [
        # 2,100 EUR exceeds the 2,000 EUR, but nets only 1,976.04 EUR.
        pytest.param([2_100.0], 0.0, None, id="etf-short-after-tax"),
        pytest.param([1_400.0, 700.0], 0.0, None, id="two-etfs-short"),
        # (2,000 - 0.26375 * 1,000) / (1 - 0.26375 * 0.7) = 2,129.39
        pytest.param([2_129.38], 0.0, None, id="etf-just-not-enough"),
        pytest.param([2_129.40], 0.0, 2_129.388, id="etf-just-enough"),
        pytest.param([1_419.60, 709.80], 0.0, 2_129.388, id="two-etfs-enough"),
        # Cash is untaxed, so the taxable share of the sale is 60%:
        # 1,736.25 / (1 - 0.26375 * 0.6) = 2,062.67
        pytest.param([1_800.0], 300.0, 2_062.667, id="etf-and-cash-enough"),
        pytest.param([0.0], 2_000.01, 2_000.0, id="cash-just-enough"),
        pytest.param([0.0], 1_999.99, None, id="cash-just-not-enough"),
    ],
)
def test_notgroschen_topup_must_be_covered_after_tax(
    etf_values: list[float], cash_value: float, gross: float | None
) -> None:
    """Top up in full if the sale covers it after tax, else not at all."""
    profile = UserProfile(
        current_age_years=67,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etfs = [
        Asset(
            name=f"ETF {number}",
            asset_type=AssetType.ETF,
            current_value=value,
            initial_cost_basis=0.0,
            annual_gain_rate=0.0,
        )
        for number, value in enumerate(etf_values)
    ]
    cash = Asset("Cash", AssetType.CASH, cash_value, annual_gain_rate=0.0)
    buffer_ = Asset(
        name="Notgroschen",
        asset_type=AssetType.CASH,
        current_value=200_000.0,
        annual_gain_rate=0.0,
        notgroschen=True,
        notgroschen_keep_inflation=True,
        notgroschen_inflation_rate=1.01**12 - 1,
    )

    month = forecast_wealth(profile, [*etfs, cash, buffer_]).loc[1]

    available = sum(etf_values) + cash_value
    top_up = 0.0 if gross is None else 2_000.0
    sold = gross or 0.0
    assert month["Notgroschen"] == pytest.approx(200_000.0 + top_up)
    assert month["taxes"] == pytest.approx(sold - top_up, abs=1e-3)
    assert month["net_cashflow"] == pytest.approx(0.0, abs=1e-6)
    # Anything below the sum of the assets would be debt.
    assets_left = 200_000.0 + top_up + available - sold
    assert month["total"] == pytest.approx(assets_left, abs=1e-3)


@pytest.mark.spec("NOTG-01", "NOTG-02")
def test_notgroschen_topup_is_full_or_skipped_and_never_borrows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Top up in full or not at all, without debt, over random plans."""
    top_up = forecast._apply_notgroschen_topup
    done = skipped = 0

    def checked(
        params: forecast._EngineParams,
        state: forecast._MonthlyState,
        age_months: int,
    ) -> None:
        nonlocal done, skipped
        before = deepcopy(state)
        top_up(params, state, age_months)
        assert state.debt == before.debt
        if state.balances == before.balances:
            skipped += 1
            assert state == before
        else:
            done += 1
            ((index, buffer_),) = params.notgroschen_indices
            real_rate = (1 + buffer_.notgroschen_inflation_rate) / 1.01
            assert state.balances[index] == pytest.approx(
                before.balances[index] * real_rate ** (1 / 12), abs=1e-6
            )

    monkeypatch.setattr(forecast, "_apply_notgroschen_topup", checked)
    rng = random.Random(1)
    for _ in range(100):
        profile = UserProfile(
            current_age_years=66,
            retirement_age=67,
            end_age=75,
            debt_interest_rate=rng.choice([0.0, 0.08]),
        )
        sources = [
            Asset(
                name=f"Source {number}",
                asset_type=asset_type,
                current_value=rng.uniform(0.0, 30_000.0),
                initial_cost_basis=rng.choice([None, 0.0, 10_000.0]),
                annual_gain_rate=rng.uniform(0.0, 0.08),
                bav_retirement_age=68,
                bav_strategy=rng.choice(list(BAVStrategy)),
            )
            for number, asset_type in enumerate(
                [AssetType.ETF, AssetType.ETF, AssetType.CASH, AssetType.BAV]
            )
            if number == 0 or rng.random() < 0.5
        ]
        buffer_ = Asset(
            name="Notgroschen",
            asset_type=AssetType.CASH,
            current_value=rng.uniform(5_000.0, 200_000.0),
            annual_gain_rate=0.01,
            notgroschen=True,
            notgroschen_keep_inflation=True,
            notgroschen_inflation_rate=rng.uniform(0.02, 0.12),
        )
        # A bAV transfer needs an ETF and a regular Cash asset as targets.
        cash = Asset("Cash", AssetType.CASH, 0.0, annual_gain_rate=0.0)
        plan = WithdrawalPlan(monthly_withdrawal=rng.choice([0.0, 500.0]))
        forecast_wealth(profile, [*sources, cash, buffer_], plan)

    assert done > 100
    assert skipped > 100


@pytest.mark.spec("PENS-01", "PENS-05")
def test_salary_growth_raises_the_accrued_state_pension() -> None:
    """Earn more pension in later working years as the salary grows."""
    profile = UserProfile(
        current_age_years=47,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    asset = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )

    def total_at_end(salary_growth_rate: float) -> float:
        pension = StatePension(
            current_monthly_amount=350.0,
            monthly_growth_per_working_year=30.0,
            start_age=67,
            tax_rate=0.0,
            adjustment_rate=0.0,
            salary_growth_rate=salary_growth_rate,
        )
        result = forecast_wealth(
            profile=profile,
            assets=[asset],
            withdrawal=WithdrawalPlan(
                monthly_withdrawal=3_000.0, state_pension=pension
            ),
        )
        return float(result["total"].iloc[-1])

    # A higher pension covers more of the withdrawal, so less is borrowed.
    assert total_at_end(0.02) > total_at_end(0.0)
    assert total_at_end(0.0) > total_at_end(-0.02)


@pytest.mark.spec("PENS-05")
def test_salary_growth_accrues_progressively_over_working_years() -> None:
    """Grow the accrued pension year by year, not in one jump."""
    profile = UserProfile(
        current_age_years=60,
        retirement_age=67,
        end_age=68,
        average_inflation_rate=0.0,
    )
    etf = Asset(
        name="ETF",
        asset_type=AssetType.ETF,
        current_value=0.0,
        annual_gain_rate=0.0,
        monthly_contribution=0.0,
    )
    pension = StatePension(
        current_monthly_amount=0.0,
        monthly_growth_per_working_year=120.0,
        # Drawn while still working, so the invested amount exposes the
        # accrual month by month.
        start_age=63,
        tax_rate=0.0,
        adjustment_rate=0.0,
        salary_growth_rate=0.10,
    )

    result = forecast_wealth(
        profile=profile,
        assets=[etf],
        withdrawal=WithdrawalPlan(
            monthly_withdrawal=0.0, state_pension=pension
        ),
    )

    # Pension paid at 4 and 6 working years, against the geometric accrual,
    # reduced for the four years of early start (63 instead of 67).
    reduction = 1 - get_config().drv.rentenabschlag_pro_jahr * 4
    for years in (4, 6):
        month = (63 - 60) * 12 + (years - 3) * 12
        expected = 120.0 * (1.10**years - 1) / 0.10 * reduction
        assert result.loc[month, "net_cashflow"] == pytest.approx(expected)
