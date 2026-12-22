"""Tests for the chart, the calculation and the check of the living costs."""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest
from nicegui import Client, ui

from finev import ui as page_module
from finev.cashflow import (
    INCOME_SOURCES,
    NEEDS,
    RECONCILIATION_SIGNS,
    SOURCES,
    yearly_funding,
    yearly_reconciliation,
)
from finev.forecast import explain_forecast
from finev.i18n import TRANSLATIONS, make_translator
from finev.models import Asset, AssetType, UserProfile, WithdrawalPlan
from finev.ui import _WealthPage
from finev.ui_cashflow import (
    PAYMENT_USES,
    SOURCE_COLOR_TOKENS,
    SumRow,
    breakdown_extras,
    breakdown_rows,
    funding_chart_options,
    has_living_costs,
    payment_views,
    reconciliation_view,
    round_to_sum,
)
from finev.ui_state import load_todays_money, new_asset_row
from finev.ui_view import theme_css

EN = make_translator("en")

CHARGES = NEEDS[1:]
EXTRAS = (
    "surplus_repaid",
    "surplus_invested",
    "uninvested_income",
    "interest_tax",
)


def _funding(*years: dict[str, float], first: int = 67) -> pd.DataFrame:
    """Return a yearly funding frame.

    The need is the sum of the sources, and what a year does not name as a
    charge is the net withdrawal.
    """
    rows = []
    for year in years:
        need = sum(year.get(source, 0.0) for source in SOURCES)
        charges = sum(year.get(name, 0.0) for name in CHARGES)
        rows.append(
            dict.fromkeys((*SOURCES, *CHARGES, *EXTRAS), 0.0)
            | {"need": need, "target": need - charges, "months": 12}
            | {"gross_income": 0.0, "tax_rate": 0.0}
            | year
        )
    return pd.DataFrame(rows, index=range(first, first + len(rows)))


def _number(text: str) -> int:
    return int(text.replace(",", "").removesuffix(" EUR"))


@pytest.mark.spec("FLOW-07")
def test_rounding_keeps_the_sum() -> None:
    thirds = {"a": 100 / 3, "b": 100 / 3, "c": 100 / 3, "none": 0.0}
    assert round_to_sum(thirds, 100) == {"a": 34, "b": 33, "c": 33, "none": 0}

    rng = random.Random(3)
    for _ in range(500):
        values = {
            str(key): rng.choice([0.0, rng.uniform(-900, 900)])
            for key in range(8)
        }
        opening = rng.uniform(-900, 900)
        closing = opening + sum(values.values())
        total = int(closing // 1) - int(opening // 1)
        shown = round_to_sum(values, total)
        assert sum(shown.values()) == total
        for key, value in values.items():
            assert abs(shown[key] - value) < 1 + 1e-9


@pytest.mark.spec("FLOW-09")
def test_float_noise_does_not_break_the_shown_sum() -> None:
    yearly = _yearly_check(
        opening=356_676.5, closing=359_916.4999999, contributions=3_240.0
    )
    for name in RECONCILIATION_SIGNS:
        if name != "contributions":
            yearly[name] = 0.0
    view = reconciliation_view(yearly, 70, 11, "EUR", EN)
    assert view.ok
    opening, change, closing = (_number(row.amount) for row in view.rows)
    assert opening + change == closing


@pytest.mark.spec("FLOW-09")
def test_lost_income_fails_the_check() -> None:
    # The two errors must not cancel out.
    yearly = _yearly_check(difference=-250.0, lost_income=250.5)
    view = reconciliation_view(yearly, 70, 11, "EUR", EN)
    assert not view.ok
    assert "250.50 EUR" in view.check


@pytest.mark.spec("FLOW-04")
def test_chart_has_a_bar_part_per_source_that_occurs() -> None:
    options = funding_chart_options(
        _funding(
            {"part_time_income": 600.4, "from_etf": 1_399.6},
            {
                "state_pension": 900.0,
                "from_etf": 700.0,
                "borrowed": 500.0,
                "income_tax": 60.0,
                "social_insurance": 40.0,
                "sale_tax": 30.0,
            },
        ),
        "EUR",
        EN,
    )
    *bars, withdrawal, line = options["series"]

    assert options["xAxis"]["data"] == ["67", "68"]
    assert [(bar["name"], bar["data"]) for bar in bars] == [
        ("State pension", [None, 900]),
        ("Part-time income", [600, None]),
        ("ETF", [1_400, 700]),
        ("Borrowed", [None, 500]),
    ]
    assert {(bar["type"], bar["stack"]) for bar in bars} == {
        ("bar", "sources")
    }
    assert (line["type"], line["data"]) == ("line", [2_000, 2_100])
    assert line["name"] == "Needed in total"
    assert (withdrawal["type"], withdrawal["data"]) == ("line", [2_000, 1_970])
    assert withdrawal["name"] == "Net withdrawal"
    assert withdrawal["lineStyle"]["type"] == "dashed"


@pytest.mark.spec("FLOW-04")
def test_bars_reach_the_line_in_whole_units() -> None:
    rng = random.Random(5)
    years = [
        {source: rng.uniform(0, 900) for source in SOURCES} for _ in range(40)
    ]
    options = funding_chart_options(_funding(*years), "EUR", EN)
    *bars, _, line = options["series"]
    heights = [
        sum(bar["data"][year] or 0 for bar in bars)
        for year in range(len(years))
    ]
    assert heights == line["data"]


@pytest.mark.spec("FLOW-04", "FLOW-10")
def test_every_source_has_its_color_in_both_schemes() -> None:
    light, dark = theme_css().split(".body--dark {", 1)
    assert set(SOURCE_COLOR_TOKENS) == set(SOURCES)
    for token in SOURCE_COLOR_TOKENS.values():
        assert f"{token}: " in light
        assert f"{token}: " in dark

    funding = _funding({"from_cash": 1.0, "borrowed": 1.0, "bav_payout": 1.0})
    series = funding_chart_options(funding, "EUR", EN)["series"]
    tokens = {one["name"]: one["colorToken"] for one in series}
    assert tokens == {
        "bAV payout": "--series-1",
        "Cash": "--series-6",
        "Borrowed": "--borrowed",
        "Net withdrawal": "--ink-muted",
        "Needed in total": "--ink",
    }
    # Borrowed money is also marked without color.
    striped = [one["name"] for one in series if "decal" in str(one)]
    assert striped == ["Borrowed"]


@pytest.mark.spec("FLOW-04")
def test_the_tooltip_names_short_years_and_escapes_the_currency() -> None:
    funding = _funding({"from_cash": 5.0}, {"from_cash": 5.0, "months": 1})
    tooltip = funding_chart_options(funding, 'E"</script>', EN)["tooltip"]
    assert '["Age 67", "Age 68 (1 month)"]' in tooltip[":formatter"]
    assert json.dumps('E"</script>') in tooltip[":formatter"]


@pytest.mark.spec("FLOW-07", "FLOW-14")
def test_breakdown_goes_from_the_target_to_its_parts() -> None:
    funding = _funding(
        {
            "state_pension": 1_000.0,
            "bav_payout": 200.0,
            "from_etf": 900.0,
            "from_cash": 300.0,
            "borrowed": 100.0,
            "income_tax": 150.0,
            "social_insurance": 250.0,
            "gross_income": 1_200.0,
            "tax_rate": 0.125,
            "sale_tax": 200.0,
            "surplus_invested": 0.0,
            "surplus_repaid": 12.0,
            "interest_tax": 7.6,
        }
    )
    assert breakdown_rows(funding, 67, "EUR", EN) == [
        SumRow("Net withdrawal", "1,900 EUR"),
        SumRow("Income tax", "+150 EUR"),
        SumRow("Health, care and social insurance", "+250 EUR"),
        SumRow("Tax on the ETF sale", "+200 EUR"),
        SumRow("Needed in total", "2,500 EUR", "total"),
        SumRow("State pension", "-1,000 EUR"),
        SumRow("bAV payout", "-200 EUR"),
        SumRow("From your assets", "1,300 EUR", "total"),
        SumRow("Cash", "300 EUR", "part"),
        SumRow("ETF", "900 EUR", "part"),
        SumRow("Borrowed", "100 EUR", "part"),
    ]
    assert breakdown_extras(funding, 67, "EUR", EN) == [
        SumRow("Income tax in % of the gross income", "12.5%"),
        SumRow("Surplus income, used to repay debt", "12 EUR"),
        SumRow("Tax on Cash interest, withheld from the interest", "8 EUR"),
    ]
    assert breakdown_rows(funding, 60, "EUR", EN) == []
    assert breakdown_extras(funding, 60, "EUR", EN) == []


@pytest.mark.spec("FLOW-07")
def test_shown_breakdown_adds_up() -> None:
    rng = random.Random(7)
    for _ in range(200):
        year = {
            source: rng.choice([0.0, rng.uniform(1, 900)])
            for source in SOURCES
        }
        # A deductible contribution can make the additional tax negative.
        year |= {
            "income_tax": rng.uniform(-50, 300),
            "social_insurance": rng.uniform(1, 300),
            "sale_tax": rng.choice([0.0, rng.uniform(1, 200)]),
        }
        rows = breakdown_rows(_funding(year), 67, "EUR", EN)
        need, assets = [
            at for at, row in enumerate(rows) if row.kind == "total"
        ]
        numbers = [_number(row.amount) for row in rows]
        assert sum(numbers[:need]) == numbers[need]
        assert sum(numbers[need:assets]) == numbers[assets]
        assert sum(numbers[assets + 1 :]) == numbers[assets]
        incomes = sum(1 for source in INCOME_SOURCES if year[source])
        assert assets == need + 1 + incomes


def _payments(*rows: dict[str, Any]) -> pd.DataFrame:
    """Return the frame of the engine with one row per payment."""
    empty = dict.fromkeys(PAYMENT_USES, 0.0) | {
        "age_years": 67,
        "age_months": 0,
        "name": "Estate",
        "source": "inheritance",
        "tax": 0.0,
    }
    return pd.DataFrame([empty | row for row in rows])


@pytest.mark.spec("FLOW-11")
def test_a_payment_goes_from_its_gross_amount_to_its_uses() -> None:
    payments = _payments(
        {
            "name": "Company pension",
            "source": "bav_payout",
            "gross": 40_000.0,
            "tax": 9_500.4,
            "repaid": 12_000.0,
            "to_etf": 18_499.6,
        },
        # Two payments may have the same name.
        {"gross": 5_000.0, "living_costs": 500.0, "uninvested": 4_500.0},
        {"gross": 6_000.0, "tax": 1_000.0, "to_cash": 5_000.0},
        {"gross": 7_000.0, "to_cash": 7_000.0, "age_years": 70},
    )
    bav, first, second = payment_views(payments, 67, "EUR", EN)
    assert bav.name == "Company pension"
    assert bav.rows == [
        SumRow("Amount before tax", "40,000 EUR"),
        SumRow("Tax", "-9,500 EUR"),
        SumRow("Amount after tax", "30,500 EUR", "total"),
        SumRow("Used to repay debt", "12,000 EUR", "part"),
        SumRow("Invested in ETF", "18,500 EUR", "part"),
    ]
    assert "additional income tax" in bav.note and "ten years" in bav.note
    assert first.name == second.name == "Estate"
    assert first.note == ""
    assert second.note == "The tax is the inheritance tax."
    assert first.rows == [
        SumRow("Amount before tax", "5,000 EUR"),
        SumRow("Amount after tax", "5,000 EUR", "total"),
        SumRow("Used for living costs", "500 EUR", "part"),
        SumRow("Not invested", "4,500 EUR", "part"),
    ]
    assert second.rows[-1] == SumRow("Invested in Cash", "5,000 EUR", "part")
    assert payment_views(payments, 68, "EUR", EN) == []


@pytest.mark.parametrize("source", ["bav_payout", "depot_payout"])
@pytest.mark.spec("FLOW-11")
def test_the_note_explains_the_tax_only_if_there_is_one(source: str) -> None:
    payout = {"source": source, "gross": 1_000.0}
    payments = _payments(
        payout | {"to_etf": 1_000.0},
        payout | {"tax": 200.0, "to_etf": 800.0},
    )
    free, taxed = payment_views(payments, 67, "EUR", EN)
    assert "additional income tax" not in free.note
    assert taxed.note.endswith(free.note) and "ten years" in free.note
    assert "additional income tax" in taxed.note


@pytest.mark.spec("FLOW-11")
def test_shown_payments_add_up() -> None:
    rng = random.Random(13)
    for _ in range(200):
        uses = {
            use: rng.choice([0.0, rng.uniform(1, 90_000)])
            for use in PAYMENT_USES
        }
        tax = rng.choice([0.0, rng.uniform(1, 50_000)])
        gross = sum(uses.values()) + tax
        if not gross:
            continue
        payments = _payments({"gross": gross, "tax": tax} | uses)
        (view,) = payment_views(payments, 67, "EUR", EN)
        numbers = [_number(row.amount) for row in view.rows]
        at = [row.kind for row in view.rows].index("total")
        assert sum(numbers[:at]) == numbers[at] == sum(numbers[at + 1 :])


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("FLOW-11")
def test_the_depot_note_tells_who_pays_contributions(language: str) -> None:
    """They are free of them in the compulsory insurance of pensioners."""
    texts = TRANSLATIONS[language]
    depot = texts["cashflow.one_time_note_depot_payout"]
    free, voluntary = {
        "en": ("free of health and care contributions", "Voluntary"),
        "de": ("beitragsfrei", "Freiwillig Versicherte"),
    }[language]
    assert free in depot and voluntary in depot
    assert free not in texts["cashflow.one_time_note_bav_payout"]


def _yearly_check(**overrides: float) -> pd.DataFrame:
    row = dict.fromkeys(RECONCILIATION_SIGNS, 0.0) | {
        "opening": 100_000.4,
        "growth": 5_000.3,
        "target": -12_000.0,
        "closing": 93_000.7,
        "difference": 0.0,
        "lost_income": 0.0,
        "months": 12,
    }
    return pd.DataFrame([row | overrides], index=[70])


@pytest.mark.spec("FLOW-09")
def test_check_lists_the_components_and_passes() -> None:
    view = reconciliation_view(_yearly_check(), 70, 11, "EUR", EN)

    assert view.ok
    assert view.check == "Check passed. Difference: 0 EUR"
    assert view.rows == [
        SumRow("Total at 69 years, 11 months", "100,000 EUR", "total"),
        SumRow("Growth", "+5,001 EUR"),
        SumRow("Net withdrawal", "-12,000 EUR"),
        SumRow("Total at 70 years, 11 months", "93,001 EUR", "total"),
    ]


@pytest.mark.parametrize(
    ("difference", "ok"), [(0.004, True), (0.4, False), (-250.0, False)]
)
@pytest.mark.spec("FLOW-09")
def test_an_unexplained_difference_fails_the_check(
    difference: float, ok: bool
) -> None:
    yearly = _yearly_check(difference=difference)
    view = reconciliation_view(yearly, 70, 11, "EUR", EN)
    assert view.ok is ok
    if not ok:
        assert view.check == (
            f"Check failed. Unexplained difference: {difference:,.2f} EUR"
        )


@pytest.mark.spec("FLOW-09")
def test_shown_check_adds_up_for_a_real_forecast() -> None:
    assets = [
        Asset(
            "ETF",
            AssetType.ETF,
            150_000,
            initial_cost_basis=50_000,
            monthly_contribution=333,
        ),
        Asset("Cash", AssetType.CASH, 20_000),
    ]
    profile = UserProfile(
        current_age_years=50,
        current_age_months=4,
        retirement_age=60,
        end_age=95,
    )
    yearly = yearly_reconciliation(
        explain_forecast(profile, assets, WithdrawalPlan(1_700)).cashflow
    )
    for age in yearly.index:
        view = reconciliation_view(yearly, age, 11, "EUR", EN)
        opening, *changes, closing = [_number(r.amount) for r in view.rows]
        assert view.ok
        assert opening + sum(changes) == closing


@pytest.mark.usefixtures("no_charges")
@pytest.mark.spec("FLOW-06")
def test_nothing_to_show_without_a_target_or_retirement() -> None:
    def funding(retirement_age: int, monthly: float) -> pd.DataFrame:
        profile = UserProfile(
            current_age_years=60, retirement_age=retirement_age, end_age=65
        )
        cash = Asset("Cash", AssetType.CASH, 90_000)
        plan = WithdrawalPlan(monthly_withdrawal=monthly)
        return yearly_funding(explain_forecast(profile, [cash], plan).cashflow)

    assert has_living_costs(funding(62, 500))
    assert not has_living_costs(funding(62, 0))
    assert not has_living_costs(funding(60, 500).iloc[:0])


@pytest.mark.spec("FLOW-05")
def test_the_switch_loads_from_new_and_old_states() -> None:
    assert load_todays_money({"todays_money": True}) is True
    assert load_todays_money({"log_scale": True}) is False
    assert load_todays_money(None) is False


def test_every_name_is_translated() -> None:
    keys = [
        *(f"cashflow.{name}" for name in (*SOURCES, *NEEDS, *EXTRAS)),
        *("cashflow.total_need", "cashflow.from_assets", "cashflow.tax_rate"),
        *(f"cashflow.change_{name}" for name in RECONCILIATION_SIGNS),
        *(f"cashflow.one_time_{name}" for name in ("gross", "tax", "net")),
        *(f"cashflow.one_time_{name}" for name in PAYMENT_USES),
        *(
            f"cashflow.one_time_{note}"
            for note in (
                "tax_inheritance",
                "tax_payout",
                "note_bav_payout",
                "note_depot_payout",
            )
        ),
    ]
    for language in ("en", "de"):
        assert [k for k in keys if k not in TRANSLATIONS[language]] == []


# ── The page ─────────────────────────────

#: Savings without growth and 10% inflation. Retired at 62.
STATE: dict[str, Any] = {
    "assets": [
        new_asset_row()
        | {
            "name": "Savings",
            "type": "Cash",
            "current_value": 90_000.0,
            "annual_gain_rate_pct": 0.0,
        }
    ],
    "profile": {
        "current_age_years": 60,
        "retirement_age": 62,
        "end_age": 66,
        "average_inflation_rate_pct": 10.0,
    },
    "withdrawal": {
        "monthly_withdrawal": 1_000.0,
        "state_pension_current_monthly_amount": 0.0,
    },
}

type Check = Callable[[_WealthPage], Awaitable[None] | None]


class _Page:
    """Builds the page headless with a saved state."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.notes: list[tuple[str, str | None]] = []

    def save(self, **overrides: Any) -> None:
        self.path.write_text(json.dumps(STATE | overrides))

    def run(self, check: Check) -> None:
        async def build() -> None:
            with Client(lambda: None, request=None):
                page = _WealthPage()
                page.build()
                check(page)
                page._drop_retirement_answers()

        asyncio.run(build())


@pytest.fixture
def built(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, no_charges: None
) -> _Page:
    """Return the headless page, without charges, with recorded pop-ups."""
    page = _Page(tmp_path / "state.json")
    page.save()
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(page.path))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))
    monkeypatch.setattr(page_module, "_RETIREMENT_SEARCH_DELAY_S", 60)
    monkeypatch.setattr(
        "finev.ui.ui.notify",
        lambda text, **options: page.notes.append((text, options.get("type"))),
    )
    return page


def _details(page: _WealthPage) -> list[str]:
    """Return the texts of the year in detail."""
    return [
        element.text
        for element in page.cashflow_panel.details.descendants()
        if isinstance(element, ui.label)
    ]


def _amount_after(texts: list[str], label: str) -> str:
    return texts[texts.index(label) + 1]


@pytest.mark.spec("FLOW-04", "FLOW-07", "FLOW-09")
def test_page_starts_with_the_first_year_in_retirement(built: _Page) -> None:
    def check(page: _WealthPage) -> None:
        panel = page.cashflow_panel
        assert panel.chart.options["xAxis"]["data"] == [
            "62",
            "63",
            "64",
            "65",
            "66",
        ]
        assert panel.chart.visible and not panel.empty_note.visible
        assert panel.year_note.visible
        assert panel.year.value == 62
        assert panel.year.options[66] == "Age 66 (1 month)"
        texts = _details(page)
        # 1,000 EUR after 24 to 35 months at 10% a year.
        average = sum(1_000 * 1.1 ** (m / 12) for m in range(24, 36)) / 12
        shown = f"{average:,.0f} EUR"
        assert _amount_after(texts, "Net withdrawal") == shown
        assert _amount_after(texts, "From your assets") == shown
        assert "Total at 61 years, 11 months" in texts
        assert "Check passed. Difference: 0 EUR" in texts

    built.run(check)


@pytest.mark.spec("FLOW-07")
def test_a_click_or_the_select_box_chooses_the_year(built: _Page) -> None:
    def check(page: _WealthPage) -> None:
        panel = page.cashflow_panel
        event: Any = SimpleNamespace(data_index=2)
        panel._choose_bar(event)
        assert panel.year.value == 64
        assert "Total at 64 years, 11 months" in _details(page)

        panel.year.value = 60
        assert "No withdrawal before retirement." in _details(page)
        assert "Total at 60 years, 11 months" in _details(page)

        # An edit keeps the choice while the year exists.
        panel.year.value = 65
        page.run_forecast()
        assert panel.year.value == 65
        page.end_age.value = 64
        page.run_forecast()
        assert panel.year.value == 62

    built.run(check)


@pytest.mark.spec("FLOW-05")
def test_todays_money_changes_chart_and_year_and_is_saved(
    built: _Page,
) -> None:
    def switch(page: _WealthPage) -> None:
        panel = page.cashflow_panel
        assert not panel.todays_money
        panel.switch.value = True
        assert panel.chart.options["series"][-1]["data"] == [1_000] * 5
        texts = _details(page)
        assert _amount_after(texts, "From your assets") == "1,000 EUR"
        assert any("in today's money" in text for text in texts)
        assert any("in the money of that year" in text for text in texts)

    def reopened(page: _WealthPage) -> None:
        assert page.cashflow_panel.switch.value is True
        series = page.cashflow_panel.chart.options["series"]
        assert series[-1]["data"] == [1_000] * 5

    built.run(switch)
    assert json.loads(built.path.read_text())["todays_money"] is True
    built.run(reopened)


@pytest.mark.spec("FLOW-06")
def test_page_shows_a_text_instead_of_an_empty_chart(built: _Page) -> None:
    def no_target(page: _WealthPage) -> None:
        panel = page.cashflow_panel
        assert not panel.chart.visible
        assert panel.empty_note.visible
        assert not panel.year_note.visible  # no bar to click
        assert panel.empty_note.text.startswith(
            "Nothing to show: the monthly withdrawal is 0"
        )
        assert "Check passed. Difference: 0 EUR" in _details(page)

        page.withdrawal_input.value = 500
        page.run_forecast()
        assert panel.chart.visible and not panel.empty_note.visible
        assert panel.year_note.visible

    built.save(withdrawal={"monthly_withdrawal": 0.0})
    built.run(no_target)


# ── The warning ──────────────────────────


@pytest.mark.parametrize(
    ("language", "words"),
    [
        ("en", ("From age 67", "create an ETF or Cash asset")),
        ("de", ("Ab 67 Jahren", "lege einen ETF oder Cash an")),
    ],
)
@pytest.mark.spec("WDR-08")
def test_popup_asks_once_for_an_asset(
    built: _Page, language: str, words: tuple[str, str]
) -> None:
    buffer = STATE["assets"][0] | {"notgroschen": True}
    built.save(
        language=language,
        assets=[buffer],
        profile=STATE["profile"] | {"end_age": 70},
        withdrawal={
            "monthly_withdrawal": 100.0,
            "state_pension_current_monthly_amount": 2_000.0,
        },
    )

    def check(page: _WealthPage) -> None:
        def warnings() -> list[str]:
            return [text for text, kind in built.notes if kind == "warning"]

        assert len(warnings()) == 1
        assert all(word in warnings()[0] for word in words)

        # Not again while the problem lasts, also not after a failed run.
        page.withdrawal_input.value = 200
        page.run_forecast()
        page.set_log_scale(True)
        page.end_age.value = 10
        page.run_forecast()
        page.end_age.value = 70
        page.run_forecast()
        assert len(warnings()) == 1

        page.asset_rows[0]["notgroschen"] = False
        page.run_forecast()
        assert len(warnings()) == 1
        page.asset_rows[0]["notgroschen"] = True
        page.run_forecast()
        assert len(warnings()) == 2

    built.run(check)


@pytest.mark.spec("WDR-08")
def test_popup_for_a_bav_payout_without_an_asset(built: _Page) -> None:
    bav = STATE["assets"][0] | {
        "type": "bAV",
        "bav_strategy": "lump_sum",
        "bav_retirement_age": 64,
    }
    built.save(assets=[bav], withdrawal={"monthly_withdrawal": 0.0})

    def check(page: _WealthPage) -> None:
        (warning,) = [text for text, kind in built.notes if kind == "warning"]
        assert "From age 64" in warning
        assert "create an ETF or Cash asset" in warning

    built.run(check)


@pytest.mark.spec("WDR-08")
def test_popup_ignores_the_scenario(built: _Page) -> None:
    buffer = STATE["assets"][0] | {"notgroschen": True}
    built.save(
        assets=[buffer],
        profile=STATE["profile"] | {"end_age": 70},
        withdrawal={
            "monthly_withdrawal": 5_000.0,
            "state_pension_current_monthly_amount": 2_000.0,
            "scenario": {"state_pension_current_monthly_amount": 20_000.0},
        },
    )
    built.run(lambda page: None)
    assert built.notes == []


@pytest.mark.spec("FLOW-11")
def test_page_shows_the_payments_of_the_chosen_year(built: _Page) -> None:
    """Full amounts, before and in retirement, also in today's money."""
    state = json.loads(json.dumps(STATE))
    estate = new_asset_row() | {
        "type": "Inheritance",
        "inheritance_gross_amount": 30_000.0,
    }
    state["assets"] += [
        estate | {"name": "Early estate", "inheritance_age": 61},
        estate | {"name": "Late estate", "inheritance_age": 64},
        new_asset_row()
        | {
            "name": "Company pension",
            "type": "bAV",
            "current_value": 40_000.0,
            "bav_retirement_age": 65,
        },
    ]

    def check(page: _WealthPage) -> None:
        panel = page.cashflow_panel
        heading = "One-time payments of this year"
        for todays_money in (False, True):
            panel.switch.value = todays_money
            for age, name in ((61, "Early estate"), (64, "Late estate")):
                panel.year.value = age
                texts = _details(page)
                assert heading in texts and name in texts
                assert _amount_after(texts, "Amount after tax") == "30,000 EUR"
                assert _amount_after(texts, "Invested in Cash") == "30,000 EUR"
                assert "Check passed. Difference: 0 EUR" in texts
            assert "Early estate" not in texts
            panel.year.value = 62
            assert heading not in _details(page)
            panel.year.value = 65
            texts = _details(page)
            assert "Company pension" in texts
            # The page runs without charges, so there is no tax to explain.
            assert EN("cashflow.one_time_note_bav_payout") in texts

    built.save(assets=state["assets"])
    built.run(check)
