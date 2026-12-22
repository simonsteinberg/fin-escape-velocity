"""Tests for how the page runs the retirement search and shows its answers."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from nicegui import Client

from finev import ui as page_module
from finev.ui import _WealthPage
from finev.ui_state import new_asset_row

PENDING = "Calculating ..."
UNAVAILABLE = "Not available for these inputs"

#: Savings without growth, inflation or pension. Retiring at 62 with the end
#: age 64 means 25 withdrawals.
STATE: dict[str, Any] = {
    "assets": [
        new_asset_row()
        | {
            "name": "Savings",
            "type": "Cash",
            "current_value": 25_000.0,
            "annual_gain_rate_pct": 0.0,
        }
    ],
    "profile": {
        "current_age_years": 60,
        "retirement_age": 62,
        "end_age": 64,
        "average_inflation_rate_pct": 0.0,
    },
    "withdrawal": {
        "monthly_withdrawal": 1_000.0,
        "state_pension_current_monthly_amount": 0.0,
    },
}

type Check = Callable[[_WealthPage], Awaitable[None]]


@pytest.fixture
def run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, no_charges: None
) -> Callable[[Check], None]:
    """Return a function that runs a check on the page, without charges."""
    path = tmp_path / "state.json"
    path.write_text(json.dumps(STATE))
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(path))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))
    monkeypatch.setattr(page_module, "_RETIREMENT_SEARCH_DELAY_S", 0)
    monkeypatch.setattr("finev.ui.ui.notify", lambda *_args, **_kwargs: None)

    def run_check(check: Check) -> None:
        async def build() -> None:
            with Client(lambda: None, request=None):
                page = _WealthPage()
                page.build()
                await check(page)

        asyncio.run(build())

    return run_check


def _shown(page: _WealthPage) -> tuple[str, str]:
    return page.retirement_age_answer.text, page.max_withdrawal_answer.text


def _set_inflation(page: _WealthPage, rate_pct: float) -> None:
    page.average_inflation_rate.value = rate_pct
    page._commit_profile_edit(rate_pct)


async def _finish(page: _WealthPage) -> None:
    assert page._retirement_search is not None
    await page._retirement_search


@pytest.mark.spec("RET-07", "RET-08")
def test_answers_arrive_after_the_chart(
    run: Callable[[Check], None],
) -> None:
    async def check(page: _WealthPage) -> None:
        assert page.chart.options["series"]
        assert _shown(page) == (PENDING, PENDING)

        await _finish(page)

        assert _shown(page) == ("62", "1,000 EUR")
        assert page.max_withdrawal_caption.text.endswith("retire at 62")

    run(check)


@pytest.mark.spec("RET-08")
def test_an_edit_drops_the_search_for_the_old_inputs(
    run: Callable[[Check], None],
) -> None:
    async def check(page: _WealthPage) -> None:
        outdated = page._retirement_search
        assert outdated is not None
        for _ in range(3):  # let it start
            await asyncio.sleep(0)

        page.update_asset_row(0, "current_value", 50_000.0)

        assert _shown(page) == (PENDING, PENDING)
        await _finish(page)
        assert outdated.cancelled()
        assert _shown(page) == ("60 (right away)", "2,000 EUR")

    run(check)


@pytest.mark.spec("RET-08")
def test_invalid_inputs_take_the_answers_off_the_page(
    run: Callable[[Check], None],
) -> None:
    async def check(page: _WealthPage) -> None:
        await _finish(page)

        _set_inflation(page, -150.0)  # at or below -100%: refused

        assert _shown(page) == (UNAVAILABLE, UNAVAILABLE)
        assert "62" not in page.max_withdrawal_caption.text
        assert page._retirement_search is None

        _set_inflation(page, 0.0)
        assert _shown(page) == ("62", "1,000 EUR")

    run(check)


@pytest.mark.spec("RET-08")
def test_invalid_inputs_stop_a_running_search(
    run: Callable[[Check], None],
) -> None:
    async def check(page: _WealthPage) -> None:
        outdated = page._retirement_search
        assert outdated is not None

        _set_inflation(page, -150.0)  # at or below -100%: refused
        await asyncio.wait([outdated])

        assert _shown(page) == (UNAVAILABLE, UNAVAILABLE)

    run(check)


@pytest.mark.spec("RET-08")
def test_the_log_scale_keeps_the_answers(
    run: Callable[[Check], None],
) -> None:
    async def check(page: _WealthPage) -> None:
        await _finish(page)
        page.set_log_scale(True)
        assert _shown(page) == ("62", "1,000 EUR")
        assert page._retirement_search is None

    run(check)


@pytest.mark.spec("RET-08")
def test_a_failed_search_shows_no_answer(
    run: Callable[[Check], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: object) -> Any:
        yield
        raise OverflowError("too large")

    monkeypatch.setattr(page_module, "_search_answers", fail)

    async def check(page: _WealthPage) -> None:
        await _finish(page)
        assert _shown(page) == (UNAVAILABLE, UNAVAILABLE)

    run(check)


@pytest.mark.spec("RET-07", "RET-09")
def test_a_moved_slider_adds_the_faded_scenario_answers(
    run: Callable[[Check], None],
) -> None:
    async def check(page: _WealthPage) -> None:
        page.update_asset_row(0, "annual_gain_rate_pct", 10.0)
        await _finish(page)
        assert page.retirement_age_scenario.text == ""
        assert page.max_withdrawal_scenario.text == ""
        assert page.retirement_scenario_note.text == ""
        entered = _shown(page)

        page.update_asset_row(0, "scenario", {"annual_gain_rate_pct": 15.0})
        await _finish(page)

        # The entered answers stay; the scenario follows after a slash.
        assert _shown(page) == entered
        assert page.retirement_age_scenario.text.startswith("/ ")
        withdrawal = page.max_withdrawal_scenario.text
        assert withdrawal.startswith("/ ")
        assert "(+" in withdrawal
        assert page.retirement_scenario_note.text.startswith("Faded:")
        part = page.max_withdrawal_scenario.parent_slot.parent
        assert "fev-answer-scenario" in part.classes
        assert part.visible

        page.update_asset_row(0, "scenario", {})
        await _finish(page)
        assert page.max_withdrawal_scenario.text == ""
        assert not part.visible

    run(check)
