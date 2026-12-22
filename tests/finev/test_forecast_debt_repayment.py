"""Forecast tests for the monthly repayment of debt from ETF and Cash."""

from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from finev.config import get_config
from finev.forecast import forecast_wealth
from finev.models import (
    Asset,
    AssetType,
    BAVStrategy,
    InvestmentKind,
    UserProfile,
    WithdrawalPlan,
)


def _profile(**overrides: Any) -> UserProfile:
    fields: dict[str, Any] = {
        "current_age_years": 50,
        "retirement_age": 60,
        "end_age": 61,
        "average_inflation_rate": 0.0,
        "debt_interest_rate": 0.0,
    }
    return UserProfile(**(fields | overrides))


def _asset(
    kind: AssetType, value: float = 0.0, saving: float = 0.0, **fields: Any
) -> Asset:
    defaults: dict[str, Any] = {"name": kind.value, "annual_gain_rate": 0.0}
    return Asset(
        asset_type=kind,
        current_value=value,
        monthly_contribution=saving,
        **(defaults | fields),
    )


def _purchase(price: float, age: int, **fields: Any) -> Asset:
    return _asset(
        AssetType.INVESTMENT,
        investment_amount=price,
        investment_age=age,
        **fields,
    )


def _early_retiree(**overrides: Any) -> UserProfile:
    return _profile(**({"current_age_years": 60, "end_age": 90} | overrides))


def _bav(value: float, age: int, etf_ratio: float) -> Asset:
    """Return a bAV that moves a twelfth of its value a month at that age."""
    return _asset(
        AssetType.BAV,
        value,
        bav_strategy=BAVStrategy.TRANSFER,
        bav_retirement_age=age,
        bav_transfer_etf_ratio=etf_ratio,
    )


def _depot(saving: float) -> Asset:
    return _asset(
        AssetType.ALTERSVORSORGEDEPOT,
        saving=saving,
        name="AVD",
        avd_contribute_after_retirement=True,
    )


def _assert_money_is_conserved(df: pd.DataFrame) -> None:
    """Check the bookkeeping of a forecast without growth and interest."""
    expected = df["net_cashflow"] - df["taxes"]
    if "depot_subsidy" in df:
        expected += df["depot_subsidy"]
    pd.testing.assert_series_equal(
        df["total"].diff().iloc[1:],
        expected.iloc[1:],
        check_names=False,
        atol=1e-6,
    )


@pytest.mark.spec("DEBT-01", "DEBT-04", "DEBT-06")
def test_contributions_repay_the_debt_of_a_purchase() -> None:
    # Twelve payments of 500 against a price of 7,200 leave a debt of 1,200.
    df = forecast_wealth(
        _profile(),
        [_asset(AssetType.CASH, saving=500), _purchase(7_200, age=51)],
    )

    assert list(df["Cash"].iloc[12:17]) == pytest.approx([0, 0, 0, 300, 800])
    assert list(df["total"].iloc[12:17]) == pytest.approx(
        [-1_200, -700, -200, 300, 800]
    )
    # A repayment is a transfer: only the contribution is a cashflow.
    assert list(df["net_cashflow"].iloc[13:17]) == pytest.approx([500] * 4)
    _assert_money_is_conserved(df)


@pytest.mark.spec("DEBT-01", "DEBT-04")
def test_interest_is_charged_only_on_the_unpaid_rest() -> None:
    # 1% a month: 1,200 grow to 1,212, then 712 to 719.12, then 219.12 to
    # 221.3112, which the next payment of 500 clears.
    df = forecast_wealth(
        _profile(debt_interest_rate=1.01**12 - 1),
        [_asset(AssetType.CASH, saving=500), _purchase(7_200, age=51)],
    )

    assert list(df["total"].iloc[12:16]) == pytest.approx(
        [-1_212, -719.12, -221.3112, 278.6888]
    )


@pytest.mark.spec("DEBT-04", "DEBT-05", "DEBT-06")
def test_only_etf_and_regular_cash_repay_by_balance_weight() -> None:
    # The purchase takes the 12 * 550 in ETF, Cash and bAV and leaves a debt
    # of 1,200. From then on ETF and Cash bring 500 a month.
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.ETF, saving=300, name="A"),
            _asset(AssetType.ETF, saving=100, name="B"),
            _asset(AssetType.CASH, saving=100),
            _asset(AssetType.CASH, 5_000, name="Off", active=False),
            _asset(
                AssetType.BAV,
                saving=50,
                bav_strategy=BAVStrategy.INCOME,
                bav_retirement_age=50,
            ),
            _asset(
                AssetType.CASH,
                1_000,
                name="Buffer",
                notgroschen=True,
                notgroschen_target=1_000,
            ),
            _depot(saving=100),
            _purchase(12 * 550 + 1_200, age=51),
        ],
    )

    assert (df[["A", "B", "Cash", "bAV"]].iloc[12] < 1e-9).all()
    # 1,500 are saved by month 15. The 300 left after 1,200 of debt are split
    # like the last payment: 300 to 100 to 100.
    assert df["bAV"].iloc[15] == pytest.approx(150)
    assert df["Buffer"].iloc[15] == 1_000
    assert df["AVD"].iloc[15] - df["AVD"].iloc[12] == pytest.approx(300)
    row = df.iloc[15]
    assert list(row[["A", "B", "Cash"]]) == pytest.approx([180, 60, 60])
    held = ["A", "B", "Cash", "Off", "bAV", "Buffer", "AVD"]
    assert list(
        (df[held].sum(axis=1) - df["total"]).iloc[12:17]
    ) == pytest.approx([1_200, 700, 200, 0, 0], abs=1e-9)
    _assert_money_is_conserved(df)


@pytest.mark.spec("DEBT-04", "DEBT-05")
def test_loan_keeps_its_plan_and_its_payment_comes_after_the_debt() -> None:
    # Month 12: an overdraft of 1,000 and a loan of 10,000. Each later month
    # 500 repay debt first, then the loan payment of 100 is due.
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.CASH, saving=500),
            _purchase(7_000, age=51),
            _purchase(
                10_000,
                age=51,
                name="House",
                investment_kind=InvestmentKind.LONG_TERM,
                investment_interest_rate=0.0,
                investment_monthly_payment=100,
            ),
        ],
    )

    # Debt 1,000, 600, 200, 0; loan 10,000, 9,900, 9,800, 9,700.
    assert list(df["Cash"].iloc[12:16]) == pytest.approx([0, 0, 0, 200])
    assert list(df["total"].iloc[12:16]) == pytest.approx(
        [-11_000, -10_500, -10_000, -9_500]
    )


@pytest.mark.spec("DEBT-04", "DEBT-06")
def test_sale_for_a_repayment_is_taxed_after_the_allowance() -> None:
    # A bAV moves 10,000 a month into an ETF that gains 10% a month, so every
    # following month starts with 11,000 at a cost of 10,000. 70% of the gain
    # is taxable: 700. The allowance of 1,000 covers it once and leaves 300.
    config = get_config()
    assert config.etf.steuerfreibetrag_euro == 1_000
    assert config.etf.taxable_share == pytest.approx(0.7)
    assert config.capital_gains_tax_rate == pytest.approx(0.26375)
    df = forecast_wealth(
        _profile(),
        [
            _bav(120_000, age=52, etf_ratio=1.0),
            _asset(AssetType.ETF, annual_gain_rate=1.1**12 - 1),
            _purchase(50_000, age=51),
        ],
    )

    assert list(df["taxes"].iloc[25:28]) == pytest.approx(
        [0, 400 * 0.26375, 700 * 0.26375]
    )
    debt = df["ETF"] + df["bAV"] - df["total"]
    assert list(debt.iloc[24:29]) == pytest.approx(
        [50_000, 39_000, 28_105.5, 17_290.125, 6_474.75]
    )
    # The last sale brings exactly the remaining debt after tax. 7/110 of the
    # sold value is taxable. The rest and the next transfer gain 10%.
    sold = 6_474.75 / (1 - 0.26375 * 7 / 110)
    assert df["taxes"].iloc[29] == pytest.approx(sold - 6_474.75)
    assert debt.iloc[29] == pytest.approx(0, abs=1e-9)
    assert df["ETF"].iloc[29] == pytest.approx((21_000 - sold) * 1.1)
    assert list(df["net_cashflow"].iloc[25:30]) == pytest.approx(
        [0] * 5, abs=1e-9
    )


@pytest.mark.spec("DEBT-03", "DEBT-06")
def test_taxed_repayment_never_breaks_the_insolvency_floor() -> None:
    floor = get_config().insolvency.schwelle_euro
    df = forecast_wealth(
        _profile(debt_interest_rate=0.5),
        [
            _bav(120_000, age=52, etf_ratio=1.0),
            _asset(AssetType.ETF, annual_gain_rate=1.1**12 - 1),
            _purchase(400_000, age=51),
        ],
    )

    # The debt is 220,000 at the floor. Its interest eats up every gain, and
    # the sales for the repayment are taxed from month 26 on.
    assert df["taxes"].iloc[26:36].min() > 0
    assert df["total"].iloc[12:].tolist() == pytest.approx(
        [-floor] * (len(df) - 12)
    )


@pytest.mark.spec("DEBT-04", "DEBT-07")
def test_depot_contribution_resumes_in_the_month_the_debt_is_gone() -> None:
    # Retired. Eleven contributions of 150 are paid from Cash, then a purchase
    # of 2,300 is borrowed in full. At 62 a bAV brings 1,000 a month. It
    # arrives after the repayment, so it repays debt one month later.
    df = forecast_wealth(
        _early_retiree(),
        [
            _depot(saving=150),
            _asset(AssetType.CASH, 11 * 150),
            _bav(12_000, age=62, etf_ratio=0.0),
            _purchase(2_300, age=61),
        ],
    )

    held = df["AVD"] + df["Cash"] + df["bAV"]
    debt = held - df["total"]
    assert list(debt.iloc[[12, 24, 25, 26, 27]]) == pytest.approx(
        [2_300, 2_300, 1_300, 300, 0]
    )
    # Month 27: 1,000 in Cash repay 300, pay in 150 and get the next 1,000.
    assert list(df["Cash"].iloc[24:28]) == pytest.approx(
        [1_000, 1_000, 1_000, 1_550]
    )
    paid_in = df["AVD"].diff()
    assert (paid_in.iloc[13:27] == 0).all()
    assert paid_in.iloc[27] == pytest.approx(150)
    _assert_money_is_conserved(df)


@pytest.mark.parametrize("debt", [1_234.56, 10_137_000.37, 100_000_000.37])
@pytest.mark.spec("DEBT-07")
def test_repaid_debt_leaves_no_rounding_residue(debt: float) -> None:
    # The taxed sale of two ETFs can miss a large debt by a rounding error. The
    # smallest rest would block the depot contribution of that month.
    etf = {"asset_type": AssetType.ETF, "current_value": 0.0}
    df = forecast_wealth(
        _early_retiree(),
        [
            _depot(saving=150),
            Asset(name="A", annual_gain_rate=0.37, **etf),
            Asset(name="B", annual_gain_rate=0.91, **etf),
            _bav(debt * 37, age=62, etf_ratio=1.0),
            _purchase(debt, age=61),
        ],
    )

    # One transfer is about three times the debt and clears it in month 25.
    assert df["AVD"].iloc[24] == 0
    assert df["AVD"].iloc[25] == pytest.approx(150)


@pytest.mark.spec("DEBT-04")
def test_debt_goes_before_the_buffer_refill() -> None:
    # The bAV is empty after month 35, so in month 36 its last transfer of
    # 1,000 is the only money left, and 9,000 of debt are still open.
    df = forecast_wealth(
        _early_retiree(),
        [
            _asset(
                AssetType.CASH,
                1_000,
                name="Buffer",
                notgroschen=True,
                notgroschen_target=9_000,
                saving=100,
            ),
            _asset(AssetType.ETF),
            _asset(AssetType.CASH),
            _bav(12_000, age=62, etf_ratio=1.0),
            _purchase(20_000, age=61),
        ],
    )

    assert df["bAV"].iloc[35] == pytest.approx(0)
    assert df["ETF"].iloc[35] > 900
    assert df["ETF"].iloc[36] == pytest.approx(0)
    assert df["Buffer"].iloc[36] == df["Buffer"].iloc[35]


@pytest.mark.spec("DEBT-04")
def test_debt_goes_before_a_loan_payment() -> None:
    # Cash saves 500 a month and repays debt with it. The payment of 100 is
    # borrowed until the bAV can be used in month 24, and then comes from it.
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.CASH, saving=500),
            _asset(
                AssetType.BAV,
                10_000,
                bav_strategy=BAVStrategy.INCOME,
                bav_retirement_age=52,
            ),
            _purchase(12_000, age=51, name="Car"),
            _purchase(
                10_000,
                age=51,
                name="House",
                investment_kind=InvestmentKind.LONG_TERM,
                investment_interest_rate=0.0,
                investment_monthly_payment=100,
            ),
        ],
    )

    # Month 12 borrows 6,000. Twelve months repay 500 each, and eleven
    # payments were borrowed. Paying the loan first would take less than 100
    # from the bAV, because Cash would still hold its 500.
    loan = 10_000 - 12 * 100
    assert df["bAV"].iloc[24] == pytest.approx(9_900)
    assert df["Cash"].iloc[24] == 0
    assert df["total"].iloc[24] == pytest.approx(9_900 - 1_100 - loan)


@pytest.mark.spec("DEBT-04", "DEBT-07")
def test_a_small_rest_of_the_debt_stays() -> None:
    # Twelve months save 11,988, so the purchase borrows 1,000. The next
    # month repays 999 of it.
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.CASH, saving=999),
            _purchase(12_988, age=51),
        ],
    )

    assert df["total"].iloc[12] == pytest.approx(-1_000)
    assert df["total"].iloc[13] == pytest.approx(-1)
    assert df["total"].iloc[14] == pytest.approx(998)


@pytest.mark.spec("DEBT-04", "DEBT-06")
def test_living_costs_go_before_the_debt() -> None:
    # Cash is empty after month 12, and the need of 100 is borrowed until the
    # bAV can be used. From then on each month pays its 100 first.
    df = forecast_wealth(
        _early_retiree(),
        [
            _asset(AssetType.CASH, 1_200),
            _bav(12_000, age=62, etf_ratio=0.0),
        ],
        WithdrawalPlan(monthly_withdrawal=100),
    )

    debt = df["Cash"] + df["bAV"] - df["total"]
    assert debt.iloc[23] == pytest.approx(1_100)
    # Month 24: 100 from the bAV, then a twelfth of 11,900 goes to Cash.
    moved = 11_900 / 12
    assert debt.iloc[24] == pytest.approx(1_100)
    assert df["Cash"].iloc[24] == pytest.approx(moved)
    # Month 25: Cash pays its share of the 100 and the rest repays debt.
    share = 100 * moved / 11_900
    assert debt.iloc[25] == pytest.approx(1_100 - (moved - share))
    assert debt.iloc[26] == pytest.approx(0, abs=1e-9)
    assert list(df["net_cashflow"].iloc[1:]) == pytest.approx(
        [-100] * (len(df) - 1)
    )
    _assert_money_is_conserved(df)


@pytest.mark.spec("DEBT-07")
def test_nothing_is_sold_without_debt() -> None:
    df = forecast_wealth(
        _profile(),
        [
            _asset(AssetType.ETF, 10_000, initial_cost_basis=0),
            _asset(AssetType.CASH, 6_000, saving=100),
        ],
    )

    assert (df["ETF"] == 10_000).all()
    assert df["Cash"].iloc[12] == pytest.approx(7_200)
    assert (df["taxes"] == 0).all()
