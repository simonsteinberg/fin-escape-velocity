"""Tests of the forecast chart in today's money."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from test_ui_cashflow import STATE, _Page

from finev import ui as page_module
from finev.ui import _WealthPage
from finev.ui_state import load_chart_todays_money

#: 90,000 EUR at 10% inflation, at the ages 60 to 66.
_DEFLATED = [90_000, 81_818, 74_380, 67_618, 61_471, 55_883, 50_803]
#: The same money at 20% inflation.
_DEFLATED_SCENARIO = [90_000, 75_000, 62_500, 52_083, 43_403, 36_169, 30_141]
_NOMINAL = [90_000] * 7


@pytest.fixture
def built(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, no_charges: None
) -> _Page:
    """Return the headless page, with savings that never change."""
    page = _Page(tmp_path / "state.json")
    page.save(withdrawal=STATE["withdrawal"] | {"monthly_withdrawal": 0.0})
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(page.path))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))
    monkeypatch.setattr(page_module, "_RETIREMENT_SEARCH_DELAY_S", 60)
    return page


def _save(built: _Page, **profile: Any) -> None:
    built.save(
        profile=STATE["profile"] | profile,
        withdrawal=STATE["withdrawal"] | {"monthly_withdrawal": 0.0},
    )


def _lines(page: _WealthPage) -> dict[str, list[int]]:
    return {
        series["name"]: series["data"]
        for series in page.chart.options["series"]
        if series["type"] == "line"
    }


@pytest.mark.spec("UI-11")
def test_the_switch_divides_every_line_and_the_summary(built: _Page) -> None:
    def check(page: _WealthPage) -> None:
        assert not page.chart_todays_money_toggle.value
        assert _lines(page) == {"Savings": _NOMINAL, "total": _NOMINAL}
        assert page.summary_label.text == "Total at age 66: 90,000 EUR"

        page.chart_todays_money_toggle.value = True
        assert _lines(page) == {"Savings": _DEFLATED, "total": _DEFLATED}
        assert page.summary_label.text == (
            "Total at age 66 in today's money: 50,803 EUR"
        )

        page.chart_todays_money_toggle.value = False
        assert _lines(page) == {"Savings": _NOMINAL, "total": _NOMINAL}
        assert page.summary_label.text == "Total at age 66: 90,000 EUR"

    built.run(check)


@pytest.mark.spec("UI-11")
def test_table_csv_and_living_costs_keep_the_money_of_each_year(
    built: _Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    downloads: list[str] = []
    monkeypatch.setattr(
        "finev.ui.ui.download.content",
        lambda content, *args: downloads.append(content),
    )
    built.save()  # with living costs, for their chart

    def check(page: _WealthPage) -> None:
        def others() -> tuple[Any, ...]:
            page.export_forecast_csv()
            panel = page.cashflow_panel
            return (
                page.table.rows,
                downloads[-1],
                panel.chart.options["series"],
                panel.todays_money,
                panel.switch.value,
            )

        before = others()
        lines = _lines(page)
        page.chart_todays_money_toggle.value = True
        assert _lines(page) != lines
        assert others() == before

        # Nor does the switch of the living costs change the forecast chart.
        lines = _lines(page)
        page.cashflow_panel.switch.value = True
        assert _lines(page) == lines
        assert page.chart_todays_money_toggle.value

    built.run(check)


@pytest.mark.spec("UI-11")
def test_nothing_changes_without_inflation(built: _Page) -> None:
    _save(built, average_inflation_rate_pct=0.0)

    def check(page: _WealthPage) -> None:
        lines = _lines(page)
        page.chart_todays_money_toggle.value = True
        assert _lines(page) == lines
        assert page.summary_label.text == (
            "Total at age 66 in today's money: 90,000 EUR"
        )

    built.run(check)


@pytest.mark.parametrize(
    ("log_scale", "expected"),
    [(False, [5, 2, 1, 1, 0, 0, 0]), (True, [5, 2, 1, 1, 1, 1, 1])],
)
@pytest.mark.spec("UI-11")
def test_the_log_floor_applies_to_the_deflated_values(
    built: _Page, log_scale: bool, expected: list[int]
) -> None:
    built.save(
        log_scale=log_scale,
        chart_todays_money=True,
        assets=[STATE["assets"][0] | {"current_value": 5.0}],
        profile=STATE["profile"] | {"average_inflation_rate_pct": 100.0},
        withdrawal=STATE["withdrawal"] | {"monthly_withdrawal": 0.0},
    )

    def check(page: _WealthPage) -> None:
        assert _lines(page)["total"] == expected

    built.run(check)


@pytest.mark.spec("SCEN-12")
def test_the_scenario_is_divided_by_its_own_price_level(
    built: _Page,
) -> None:
    _save(built, scenario={"average_inflation_rate_pct": 20.0})

    def check(page: _WealthPage) -> None:
        def edges() -> tuple[list[int], list[int]]:
            area = page.chart.options["series"][-1]
            assert area["type"] == "custom"
            return (
                [low for _, low, _ in area["data"]],
                [high for _, _, high in area["data"]],
            )

        def tooltip() -> str:
            total = page.chart.options["series"][-2]["tooltip"]
            return str(total[":valueFormatter"])

        page.chart_todays_money_toggle.value = True
        assert edges() == (_DEFLATED_SCENARIO, _DEFLATED)
        assert "50,803 (scenario: 30,141)" in tooltip()
        assert page.summary_label.text == (
            "Total at age 66 in today's money: 50,803 EUR"
            " (scenario: 30,141 EUR)"
        )

        page.chart_todays_money_toggle.value = False
        assert edges() == (_NOMINAL, _NOMINAL)
        assert page.summary_label.text == (
            "Total at age 66: 90,000 EUR (scenario: 90,000 EUR)"
        )

    built.run(check)


@pytest.mark.spec("UI-11")
def test_the_switch_is_saved_and_restored(built: _Page) -> None:
    def switch(page: _WealthPage) -> None:
        page.chart_todays_money_toggle.value = True

    def reopened(page: _WealthPage) -> None:
        assert page.chart_todays_money_toggle.value is True
        assert _lines(page)["total"] == _DEFLATED

    built.run(switch)
    saved = json.loads(built.path.read_text())
    assert saved["chart_todays_money"] is True
    assert saved["todays_money"] is False
    built.run(reopened)


@pytest.mark.spec("UI-11")
def test_the_switch_loads_from_new_and_old_states() -> None:
    assert load_chart_todays_money({"chart_todays_money": True}) is True
    assert load_chart_todays_money({"todays_money": True}) is False
    assert load_chart_todays_money(None) is False


@pytest.mark.spec("UI-11")
def test_the_months_of_the_starting_age_count(built: _Page) -> None:
    _save(built, current_age_months=7)

    def check(page: _WealthPage) -> None:
        page.chart_todays_money_toggle.value = True
        # 5 and 65 months after the start at 60 years and 7 months.
        assert _lines(page)["total"][:2] == [90_000, 86_496]
        assert _lines(page)["total"][-1] == 53_707

    built.run(check)


@pytest.mark.spec("UI-11")
def test_the_exact_amounts_are_divided_before_rounding(built: _Page) -> None:
    built.save(
        chart_todays_money=True,
        assets=[STATE["assets"][0] | {"current_value": 1.4}],
        # One euro buys ten times as much after every year.
        profile=STATE["profile"] | {"average_inflation_rate_pct": -90.0},
        withdrawal=STATE["withdrawal"] | {"monthly_withdrawal": 0.0},
    )

    def check(page: _WealthPage) -> None:
        assert _lines(page)["total"][:3] == [1, 14, 140]

    built.run(check)


@pytest.mark.spec("UI-11")
@pytest.mark.parametrize("todays_money", [False, True])
def test_an_asset_may_be_named_total(built: _Page, todays_money: bool) -> None:
    built.save(
        chart_todays_money=todays_money,
        assets=[STATE["assets"][0] | {"name": "total"}],
        withdrawal=STATE["withdrawal"] | {"monthly_withdrawal": 0.0},
    )

    def check(page: _WealthPage) -> None:
        assert _lines(page)["total"] == (
            _DEFLATED if todays_money else _NOMINAL
        )

    built.run(check)


@pytest.mark.spec("UI-11")
@pytest.mark.parametrize("rate", [-50.0, -99.9])
@pytest.mark.parametrize("in_scenario", [False, True])
def test_amounts_too_large_to_show_are_refused(
    built: _Page,
    monkeypatch: pytest.MonkeyPatch,
    rate: float,
    in_scenario: bool,
) -> None:
    key = "average_inflation_rate_pct"
    _save(
        built,
        current_age_years=20,
        end_age=121,
        **({"scenario": {key: rate}} if in_scenario else {key: rate}),
    )
    notes: list[str] = []
    monkeypatch.setattr(
        "finev.ui.ui.notify", lambda text, **kwargs: notes.append(text)
    )

    def check(page: _WealthPage) -> None:
        lines = _lines(page)
        notes.clear()
        page.chart_todays_money_toggle.value = True
        assert notes == [page.t("notify.values_too_large")]
        assert _lines(page) == lines

    built.run(check)
    # The choice is saved without a forecast, and the page still opens.
    assert json.loads(built.path.read_text())["chart_todays_money"] is True
    built.run(lambda page: None)


@pytest.mark.spec("SCEN-12")
def test_the_log_floor_applies_to_the_scenario_area(built: _Page) -> None:
    built.save(
        log_scale=True,
        chart_todays_money=True,
        assets=[STATE["assets"][0] | {"current_value": 5.0}],
        profile=STATE["profile"]
        | {"scenario": {"average_inflation_rate_pct": 100.0}},
        withdrawal=STATE["withdrawal"] | {"monthly_withdrawal": 0.0},
    )

    def check(page: _WealthPage) -> None:
        area = page.chart.options["series"][-1]["data"]
        assert [low for _, low, _ in area] == [5, 2, 1, 1, 1, 1, 1]

    built.run(check)
