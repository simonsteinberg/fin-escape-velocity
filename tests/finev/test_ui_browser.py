"""Browser tests for what only a real page can show.

The scheme an ``auto`` setting resolves to, the canvas chart's colors and the
section rail all live in the browser (``static/frame.js``). These tests drive
the running app in headless Chromium and are skipped where Playwright's
Chromium is not installed (``mise run install-browsers``).
"""

from __future__ import annotations

import itertools
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from finev.i18n import make_translator
from finev.ui_scenario import PENSION_FIELDS, PROFILE_FIELDS, asset_fields
from finev.ui_state import default_asset_rows, new_asset_row

pytestmark = pytest.mark.e2e

_BOOT_TIMEOUT_S = 40

#: Reads the colors ECharts actually uses, next to the active tokens.
_CHART_COLORS_JS = """() => {
  const element = document.querySelector(".fev-chart");
  const option = getElement(element).chart.getOption();
  const style = getComputedStyle(document.body);
  const token = (name) => style.getPropertyValue(name).trim();
  return {
    dark: document.body.classList.contains("body--dark"),
    actual: [option.color[0], option.color[6],
      option.yAxis[0].axisLabel.color,
      option.yAxis[0].splitLine.lineStyle.color,
      option.legend[0].textStyle.color, option.tooltip[0].backgroundColor],
    expected: ["--series-1", "--series-7", "--ink-muted", "--gridline",
      "--ink-soft", "--surface-raised"].map(token),
  };
}"""

#: Lists the field labels that are cut off with an ellipsis.
_CUT_LABELS_JS = """() => [...document.querySelectorAll(".q-field__label")]
  .filter((label) => label.scrollWidth > label.clientWidth)
  .map((label) => label.textContent)"""

#: One German label is longer than half the column can hold.
_CUT_LABELS = {
    "en": [],
    "de": ["Durchschnittliche jährliche Gehaltssteigerung (%)"],
}


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """Launch headless Chromium, or skip when it is not installed."""
    with sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except PlaywrightError as error:
            if "Executable doesn't exist" not in str(error):
                raise
            pytest.skip("Playwright Chromium is not installed")
        yield instance
        instance.close()


@pytest.fixture
def app_url(tmp_path: Path) -> Iterator[str]:
    """Run the app on a free port with isolated state."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ | {
        "WEALTH_APP_PORT": str(port),
        "WEALTH_APP_STATE_PATH": str(tmp_path / "state.json"),
        "WEALTH_APP_PROFILES_DIR": str(tmp_path / "profiles"),
        "WEALTH_APP_OPEN_BROWSER": "0",
    }
    # NiceGUI switches to its screen-test mode when this is set.
    env.pop("PYTEST_CURRENT_TEST", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "finev.app"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
    )
    url = f"http://127.0.0.1:{port}/"
    try:
        deadline = time.monotonic() + _BOOT_TIMEOUT_S
        while True:
            try:
                urllib.request.urlopen(url, timeout=2).close()
                break
            except urllib.error.URLError, OSError:
                assert process.poll() is None, "app exited early"
                assert time.monotonic() < deadline, "app never answered"
                time.sleep(0.3)
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


def _open(browser: Browser, url: str, width: int = 1600) -> Page:
    """Open the page with an OS preference for dark and wait for the chart."""
    page = browser.new_page(
        viewport={"width": width, "height": 900}, color_scheme="dark"
    )
    page.goto(url)
    page.locator(".fev-rail a[aria-current]").wait_for(state="attached")
    return page


def _assert_chart_matches_scheme(page: Page, dark: bool) -> None:
    page.wait_for_function(
        "dark => document.body.classList.contains('body--dark') === dark",
        arg=dark,
    )
    page.wait_for_timeout(200)
    colors = page.evaluate(_CHART_COLORS_JS)
    assert colors["dark"] is dark
    assert colors["actual"] == colors["expected"]


@pytest.mark.spec("UI-02", "UI-05")
def test_chart_follows_auto_toggle_and_os_changes(
    browser: Browser, app_url: str
) -> None:
    page = _open(browser, app_url)
    toggle = page.get_by_role("button", name="Color scheme")
    hidden = """getElement(document.querySelector(".fev-chart")).chart
      .getOption().legend[0].selected.Notgroschen"""
    page.evaluate(
        """getElement(document.querySelector(".fev-chart")).chart
          .dispatchAction({type: "legendUnSelect", name: "Notgroschen"})"""
    )

    _assert_chart_matches_scheme(page, dark=True)  # auto, OS dark
    page.emulate_media(color_scheme="light")
    _assert_chart_matches_scheme(page, dark=False)  # auto, OS light
    toggle.click()
    _assert_chart_matches_scheme(page, dark=False)  # light
    toggle.click()
    _assert_chart_matches_scheme(page, dark=True)  # dark
    # A series hidden through the legend stays hidden throughout.
    assert page.evaluate(hidden) is False
    # A new series count replaces the chart options; the theme must survive.
    page.get_by_role("button", name="Add asset").click()
    page.wait_for_timeout(500)
    _assert_chart_matches_scheme(page, dark=True)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_quasar_controls_and_focus_ring_use_the_brand_color(
    browser: Browser, app_url: str, scheme: Literal["light", "dark"]
) -> None:
    page = _open(browser, app_url)
    page.emulate_media(color_scheme=scheme)
    page.get_by_role("switch", name="Log scale").click()
    # Move focus by keyboard, so :focus-visible applies to the button.
    page.get_by_role("button", name="File", exact=True).focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(600)

    colors = page.evaluate("""() => {
      const probe = document.body.appendChild(document.createElement("i"));
      probe.style.color = "var(--brand)";
      const ring = getComputedStyle(document.activeElement);
      return {
        brand: getComputedStyle(probe).color,
        switch: getComputedStyle(
          document.querySelector(".q-toggle__inner--truthy")).color,
        ring: ring.outlineColor,
        ringStyle: ring.outlineStyle,
      };
    }""")

    assert colors["switch"] == colors["ring"] == colors["brand"]
    assert colors["ringStyle"] == "solid"


@pytest.mark.spec("UI-02", "UI-05")
def test_rail_scrolls_its_own_frame_and_marks_the_section(
    browser: Browser, app_url: str
) -> None:
    page = _open(browser, app_url)
    link = page.get_by_role("link", name="Yearly table")
    active = page.locator(".fev-rail a[aria-current]")
    assert active.inner_text().endswith("Profile")

    link.click()
    page.wait_for_timeout(1000)

    assert active.inner_text().endswith("Yearly table")
    tops = page.evaluate(
        "[...document.querySelectorAll('.fev-frame')].map(f => f.scrollTop)"
    )
    assert tops[0] == 0 < tops[1]
    assert page.evaluate("document.scrollingElement.scrollTop") == 0
    assert page.url == app_url

    # Reading on with the wheel hands the marking back to the position.
    page.locator(".fev-inputs").hover()
    page.mouse.wheel(0, 500)
    page.wait_for_timeout(500)
    assert active.inner_text().endswith("State pension")


def test_rail_link_moves_the_tab_order_to_its_section(
    browser: Browser, app_url: str
) -> None:
    page = _open(browser, app_url)
    page.get_by_role("link", name="Forecast chart").press("Enter")
    page.keyboard.press("Tab")
    expect(page.get_by_role("switch", name="Log scale")).to_be_focused()


def test_drawer_keyboard_focus(browser: Browser, app_url: str) -> None:
    page = _open(browser, app_url, width=900)
    menu = page.locator(".fev-menu")
    rail = page.locator(".fev-rail")

    menu.press("Enter")
    expect(page.get_by_role("link", name="Profile")).to_be_focused()
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()

    # Tabbing past the last link closes the drawer.
    menu.press("Enter")
    page.get_by_role("link", name="Yearly table").focus()
    expect(rail).to_be_visible()
    page.keyboard.press("Tab")
    expect(rail).to_be_hidden()
    assert page.evaluate("document.activeElement !== document.body")

    # A link hides the drawer but hands focus to its section.
    menu.press("Enter")
    page.get_by_role("link", name="Assets").press("Enter")
    expect(rail).to_be_hidden()
    assert (
        page.evaluate(
            "document.activeElement.querySelector('[role=heading]').textContent"
        )
        == "Assets"
    )

    # The menu button still closes an open drawer.
    menu.click()
    expect(rail).to_be_visible()
    menu.click()
    expect(rail).to_be_hidden()


def test_total_column_casts_a_shadow_only_over_hidden_columns(
    browser: Browser, app_url: str
) -> None:
    opacity = """getComputedStyle(
      document.querySelector(".q-table tbody tr > :last-child"), "::after"
    ).opacity"""
    assert _open(browser, app_url, 1920).evaluate(opacity) == "0"

    page = _open(browser, app_url, 390)
    assert page.evaluate(opacity) == "1"
    page.evaluate(
        "document.querySelector('.q-table__middle').scrollLeft = 9999"
    )
    page.wait_for_timeout(200)
    assert page.evaluate(opacity) == "0"


@pytest.mark.parametrize("width", [1600, 390])
@pytest.mark.spec("UI-03", "UI-06")
def test_disclaimer_is_visible_and_follows_the_language(
    browser: Browser, app_url: str, width: int
) -> None:
    page = _open(browser, app_url, width)
    english, german = (
        page.get_by_text(make_translator(language)("disclaimer.notice"))
        for language in ("en", "de")
    )
    expect(english).to_be_visible()

    page.get_by_role("button", name="DE", exact=True).click()
    expect(german).to_be_visible()
    expect(english).to_have_count(0)


def test_field_labels_fit_their_column(browser: Browser, app_url: str) -> None:
    page = _open(browser, app_url)
    assert page.evaluate(_CUT_LABELS_JS) == _CUT_LABELS["en"]

    page.get_by_role("button", name="DE", exact=True).click()
    page.get_by_role("link", name="Jahrestabelle").wait_for()
    page.wait_for_timeout(500)
    assert page.evaluate(_CUT_LABELS_JS) == _CUT_LABELS["de"]


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("UI-11")
def test_the_chart_switches_fit_on_a_phone(
    browser: Browser, app_url: str, tmp_path: Path, language: str
) -> None:
    (tmp_path / "state.json").write_text(json.dumps({"language": language}))
    t = make_translator(language)
    page = _open(browser, app_url, width=390)
    chart = page.locator(".fev-output", has=page.locator(".fev-chart")).first

    for key in ("cashflow.todays_money", "chart.log_scale"):
        switch = chart.get_by_role("switch", name=t(key))
        expect(switch).to_be_visible()
        assert switch.evaluate("""(element) => {
            const box = element.getBoundingClientRect();
            const label = element.querySelector(".q-toggle__label");
            return box.left >= 0 && box.right <= innerWidth
              && label.scrollWidth <= label.clientWidth;
          }""")


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("SCEN-01")
def test_sliders_fit_on_a_phone(
    browser: Browser, app_url: str, tmp_path: Path, language: str
) -> None:
    # The slider of the partner's income is there only for a couple.
    state = {"language": language, "profile": {"filing_status": "married"}}
    (tmp_path / "state.json").write_text(json.dumps(state))
    t = make_translator(language)
    page = _open(browser, app_url, width=390)

    sliders = page.get_by_role("slider", name=t("rate.slider").format(rate=""))
    expect(sliders).to_have_count(
        len(PROFILE_FIELDS)
        + len(PENSION_FIELDS)
        + sum(len(asset_fields(row)) for row in default_asset_rows())
    )
    # A disabled slider shows no scenario value.
    assert page.evaluate("""() => [...document.querySelectorAll(
        ".fev-scenario")].every((cell) => {
          const box = cell.getBoundingClientRect();
          const text = cell.querySelector(".fev-scenario-rate");
          const off = cell.querySelector(".q-slider.disabled") !== null;
          return box.width > 280 && box.right <= innerWidth
            && (off || text.textContent.length > 0)
            && text.scrollWidth <= text.clientWidth;
        })""")


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("BAV-10", "BAV-11")
def test_an_old_bav_row_fits_the_layout_and_can_be_switched(
    browser: Browser,
    app_url: str,
    tmp_path: Path,
    language: Literal["en", "de"],
) -> None:
    old = {
        "name": "Pension",
        "type": "bAV",
        "current_value": 50_000,
        "bav_strategy": "income",
        "bav_retirement_age": 67,
        "bav_transfer_etf_ratio_pct": 50,
    }
    (tmp_path / "state.json").write_text(
        json.dumps({"language": language, "assets": [old]})
    )
    t = make_translator(language)
    page = _open(browser, app_url)
    row = page.locator(".fev-asset")
    end_age = row.get_by_role("spinbutton", name=t("asset.bav_payout_end_age"))
    expect(end_age).to_have_value("85")
    option = row.get_by_role("combobox", name=t("asset.bav_payout_option"))
    assert page.evaluate(_CUT_LABELS_JS) == _CUT_LABELS[language]

    end_age.fill("88")
    end_age.press("Enter")
    expect(row).to_contain_text(t("asset.bav_monthly").format(end=88))
    page.set_viewport_size({"width": 390, "height": 900})
    page.wait_for_timeout(300)
    assert row.evaluate("e => e.scrollWidth <= e.clientWidth")

    option.click()
    page.get_by_role("option", name=t("asset.bav_lump_sum")).click()
    expect(end_age).to_have_count(0)
    saved = json.loads((tmp_path / "state.json").read_text())["assets"][0]
    assert saved["bav_strategy"] == "lump_sum"
    assert saved["bav_payout_end_age"] == 88
    assert "bav_transfer_etf_ratio_pct" not in saved


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("payout", ["monthly", "lump_sum"])
def test_depot_row_fits_the_layout(
    browser: Browser,
    app_url: str,
    tmp_path: Path,
    payout: str,
    language: Literal["en", "de"],
) -> None:
    depot = {
        "name": "Depot",
        "type": "Altersvorsorgedepot",
        "monthly_contribution": 150,
        "avd_payout_option": payout,
    }
    etf = {"name": "World", "type": "ETF", "current_value": 60000}
    (tmp_path / "state.json").write_text(
        json.dumps(
            {
                "language": language,
                "assets": [new_asset_row() | etf, new_asset_row() | depot],
            }
        )
    )
    t = make_translator(language)
    page = _open(browser, app_url)

    row = page.locator(".fev-asset").nth(1)
    groups = row.get_by_role("heading", level=3)
    assert groups.all_inner_texts() == [
        t("asset.avd_subsidy"),
        t("asset.avd_payout"),
    ]
    size = "e => parseFloat(getComputedStyle(e).fontSize)"
    title = page.get_by_role("heading", level=2).first
    assert groups.first.evaluate(size) < title.evaluate(size)
    # The label ends in a placeholder for the legal maximum.
    lump_label = t("asset.avd_lump_sum_ratio").split("{")[0]
    lump_sum = row.get_by_role("spinbutton", name=lump_label)
    assert lump_sum.count() == (payout == "lump_sum")
    assert page.evaluate(_CUT_LABELS_JS) == _CUT_LABELS[language]

    # The depot is a line in a theme color; its subsidy is table-only.
    chart = page.evaluate("""() => {
      const chart = getElement(document.querySelector(".fev-chart")).chart;
      const style = getComputedStyle(document.body);
      return {
        names: chart.getOption().series.map((series) => series.name),
        depot: chart.getVisual({seriesIndex: 1}, "color"),
        token: style.getPropertyValue("--series-2").trim(),
      };
    }""")
    assert chart["names"] == ["World", "Depot", "total"]
    assert chart["depot"] == chart["token"]
    headers = page.locator(".q-table th").all_text_contents()
    assert any(t("table.depot_subsidy") in text for text in headers)

    # On a phone the total stays in view beside the extra column.
    page.set_viewport_size({"width": 390, "height": 900})
    page.wait_for_timeout(300)
    assert page.evaluate("""() => {
      const frame = document.querySelector(".q-table__middle");
      const total = frame.querySelector("tbody tr > :last-child");
      const gap = frame.getBoundingClientRect().right
        - total.getBoundingClientRect().right;
      return frame.scrollWidth > frame.clientWidth && Math.abs(gap) < 2;
    }""")


@pytest.mark.parametrize("width", [1280, 900, 390])
@pytest.mark.spec("UI-02", "UI-05")
def test_narrow_window_keeps_everything_reachable(
    browser: Browser, app_url: str, width: int
) -> None:
    page = _open(browser, app_url, width)
    menu = page.get_by_role("button", name="Sections")
    rail = page.locator(".fev-rail")
    assert not rail.is_visible()

    for name in ("File", "Export", "About", "Color scheme", "DE"):
        box = page.get_by_role("button", name=name, exact=True).bounding_box()
        assert box is not None
        assert box["x"] >= 0 and box["x"] + box["width"] <= width
        assert box["y"] >= 0 and box["y"] + box["height"] <= 56

    menu.click()
    assert rail.is_visible()
    assert menu.get_attribute("aria-expanded") == "true"
    page.keyboard.press("Escape")
    assert not rail.is_visible()

    menu.click()
    page.get_by_role("link", name="Yearly table").click()
    page.wait_for_timeout(1000)
    assert not rail.is_visible()
    heading = page.get_by_role("heading", name="Yearly table").bounding_box()
    assert heading is not None and 0 < heading["y"] < 900
    # Nothing is cut off sideways.
    assert page.evaluate("document.documentElement.scrollWidth") <= width


@pytest.mark.spec("UI-05")
def test_page_is_quiet_and_stays_local(browser: Browser, app_url: str) -> None:
    context = browser.new_context()
    page = context.new_page()
    problems: list[str] = []
    external: list[str] = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on(
        "console",
        lambda message: (
            problems.append(message.text) if message.type == "error" else None
        ),
    )
    page.on(
        "request",
        lambda request: (
            None
            if request.url.startswith((app_url, "data:", "blob:"))
            else external.append(request.url)
        ),
    )
    page.goto(app_url)
    page.locator(".fev-rail a[aria-current]").wait_for(state="attached")
    page.wait_for_timeout(500)
    context.close()

    assert problems == []
    assert external == []


@pytest.mark.spec("SCEN-01")
def test_fast_key_presses_commit_the_shown_slider_value(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    page = _open(browser, app_url)
    t = make_translator("en")
    name = t("rate.slider").format(rate=t("profile.inflation"))
    slider = page.get_by_role("slider", name=name)
    slider.focus()
    # No pause: faster than the slider sends its value while it moves.
    for _ in range(4):
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(1000)

    # 2% in steps of 0.1, from -3% (position 0) to 7%.
    assert slider.get_attribute("aria-valuenow") == "54"
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["profile"]["scenario"] == {"average_inflation_rate_pct": 2.4}
    page.close()


#: A forecast that ends in debt, with a scenario that does not (6% and 9%).
_SCENARIO_STATE = {
    "color_scheme": "light",
    "assets": [
        new_asset_row()
        | {
            "name": "World",
            "current_value": 60_000.0,
            "scenario": {"annual_gain_rate_pct": 9.0},
        }
    ],
}

#: Reads the painted area and the chart parts it must not disturb.
_AREA_JS = """() => {
  const chart = getElement(document.querySelector(".fev-chart")).chart;
  const option = chart.getOption();
  const token = (n) => getComputedStyle(document.body)
    .getPropertyValue(`--series-${n}`).trim();
  const shapes = chart.getZr().storage.getDisplayList();
  const areas = shapes.filter((shape) => shape.style.opacity === 0.22);
  const bounds = (shape) => {
    const { x, y, width, height } = shape.getBoundingRect();
    return { x, y, right: x + width, bottom: y + height };
  };
  const named = option.series.map((series) => series.name);
  const total = named.indexOf("total");
  const at = (index, value) =>
    chart.convertToPixel({ seriesIndex: total }, [index, value]);
  return {
    series: option.series.map((series) => `${series.type} ${series.name}`),
    colors: option.series.map((_, i) =>
      chart.getVisual({ seriesIndex: i }, "color")),
    tokens: [1, 2, 3, 4].map(token),
    legend: chart.getModel().getComponent("legend").getData()
      .map((item) => item.get("name")),
    areas: areas.map((shape) => ({
      fill: shape.style.fill,
      stroke: shape.style.stroke ?? null,
      z: shape.z,
      ...bounds(shape),
    })),
    lineZ: Math.min(...shapes.filter((shape) => shape.type === "ec-polyline")
      .map((shape) => shape.z)),
    edges: option.series.filter((s) => s.type === "custom")
      .flatMap((s) => s.data.map(([x, low, high]) =>
        [at(x, low)[1], at(x, high)[1]])),
    plot: chart.getModel().getComponent("grid").coordinateSystem.getRect(),
  };
}"""


def _open_state(
    browser: Browser, url: str, path: Path, state: dict[str, Any]
) -> Page:
    """Open the page from a saved state."""
    path.write_text(json.dumps(state))
    page = _open(browser, url)
    page.wait_for_timeout(300)
    return page


def _select(page: Page, action: str, name: str) -> None:
    page.evaluate(
        """([type, name]) => getElement(document.querySelector(".fev-chart"))
          .chart.dispatchAction({type, name})""",
        [action, name],
    )
    page.wait_for_timeout(100)


@pytest.mark.parametrize("log_scale", [False, True])
@pytest.mark.spec("SCEN-03")
def test_scenario_is_a_borderless_area_behind_the_lines(
    browser: Browser, app_url: str, tmp_path: Path, log_scale: bool
) -> None:
    page = _open_state(
        browser,
        app_url,
        tmp_path / "state.json",
        _SCENARIO_STATE | {"log_scale": log_scale},
    )
    chart = page.evaluate(_AREA_JS)

    assert chart["series"] == ["line World", "line total", "custom total"]
    assert chart["legend"] == ["World", "total"]
    # Lines keep the colors they have without a scenario; the area shares
    # one.
    assert chart["colors"] == [
        chart["tokens"][0],
        chart["tokens"][1],
        chart["tokens"][1],
    ]
    (area,) = chart["areas"]
    assert area["fill"] == chart["tokens"][1]
    assert area["stroke"] is None
    assert area["z"] < chart["lineZ"]
    # It covers the whole area, down to the debt on the linear axis and past
    # the bottom of the log axis, where the plot area clips it.
    highest = min(upper for _, upper in chart["edges"])
    lowest = max(lower for lower, _ in chart["edges"])
    assert area["y"] == pytest.approx(highest, abs=1)
    assert area["bottom"] == pytest.approx(lowest, abs=1)
    plot_bottom = chart["plot"]["y"] + chart["plot"]["height"]
    assert (area["bottom"] > plot_bottom + 1) == log_scale
    assert area["right"] - area["x"] > 0.9 * chart["plot"]["width"]


def test_area_edge_follows_the_total_line_exactly(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    # With a higher scenario, the lower edge is the total line itself, also
    # between the yearly points and around the kink of a purchase.
    row = _SCENARIO_STATE["assets"][0]
    car = new_asset_row() | {
        "name": "Car",
        "type": "Investment",
        "investment_amount": 30_000.0,
        "investment_age": 63,
    }
    page = _open_state(
        browser,
        app_url,
        tmp_path / "state.json",
        {
            "assets": [row, car],
            "profile": {"current_age_years": 60, "end_age": 72},
        },
    )
    page.wait_for_timeout(1200)  # the line's entry animation
    gap = page.evaluate("""() => {
      const shapes = getElement(document.querySelector(".fev-chart")).chart
        .getZr().storage.getDisplayList();
      const lines = shapes.filter((shape) => shape.type === "ec-polyline");
      const area = shapes.find((shape) => shape.style.opacity === 0.22);
      const numbers = (shape) => {
        shape.getBoundingRect();
        const { data, _len: length } = shape.path;
        return [...data].slice(0, length);
      };
      // Path data mixes command codes and coordinates; compare the curve
      // points of the line with all curve points of the area.
      const curves = (shape) => {
        const data = numbers(shape);
        const found = [];
        for (let i = 0; i < data.length;) {
          const command = data[i];
          if (command === 3) found.push(data.slice(i + 1, i + 7));
          i += { 1: 3, 2: 3, 3: 7, 4: 5, 5: 9, 6: 1, 7: 5 }[command];
        }
        return found;
      };
      // The area runs back along its lower edge, so turn its curves around.
      const edge = curves(area);
      const ends = edge.map((c, i) => [
        ...c.slice(2, 4), ...c.slice(0, 2), ...(edge[i - 1] ?? c).slice(4)]);
      const total = curves(lines.at(-1)).slice(1);
      return Math.max(...total.map((curve) => Math.min(...ends.map((end) =>
        Math.max(...curve.map((value, k) => Math.abs(value - end[k])))))));
    }""")
    assert gap < 0.5


@pytest.mark.spec("SCEN-03")
def test_hiding_the_total_hides_its_area_until_it_returns(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    page = _open_state(
        browser, app_url, tmp_path / "state.json", _SCENARIO_STATE
    )

    def areas() -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = page.evaluate(_AREA_JS)["areas"]
        return found

    _select(page, "legendUnSelect", "total")
    assert areas() == []
    # Neither a scheme change nor a forecast update brings it back.
    page.get_by_role("button", name="Color scheme").click()
    _assert_chart_matches_scheme(page, dark=True)
    assert areas() == []
    rate = page.get_by_label("Annual gain (%)", exact=True)
    rate.fill("8")
    rate.press("Enter")
    page.wait_for_timeout(500)
    assert areas() == []

    _select(page, "legendSelect", "total")
    chart = page.evaluate(_AREA_JS)
    assert [area["fill"] for area in chart["areas"]] == [chart["tokens"][1]]

    # The area also follows a live scheme change while it is shown.
    page.get_by_role("button", name="Color scheme").click()
    _assert_chart_matches_scheme(page, dark=True)  # auto, OS dark
    page.emulate_media(color_scheme="light")
    _assert_chart_matches_scheme(page, dark=False)
    light = page.evaluate(_AREA_JS)
    assert light["tokens"] != chart["tokens"]
    assert [area["fill"] for area in light["areas"]] == [light["tokens"][1]]


@pytest.mark.spec("SCEN-01", "SCEN-03")
def test_area_comes_and_goes_without_disturbing_the_lines(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    rows = [
        new_asset_row() | {"name": name, "current_value": 50_000.0}
        for name in ("A", "B")
    ]
    page = _open_state(
        browser, app_url, tmp_path / "state.json", {"assets": rows}
    )
    before = page.evaluate(_AREA_JS)
    assert before["areas"] == []
    _select(page, "legendUnSelect", "B")
    slider = page.get_by_role(
        "slider", name="Average inflation rate (%): scenario slider"
    )
    rate = page.locator(".fev-scenario", has=slider).locator(
        ".fev-scenario-rate"
    )
    expect(rate).to_have_text("Scenario: 2.0%")

    def press(key: str) -> dict[str, Any]:
        slider.press(key)  # the key's release is the slider's release
        page.wait_for_timeout(500)
        chart: dict[str, Any] = page.evaluate(_AREA_JS)
        return chart

    shown = press("ArrowRight")
    expect(rate).to_have_text("Scenario: 2.1%")
    assert len(shown["areas"]) == 1
    assert shown["colors"][:3] == before["colors"]
    hidden = """getElement(document.querySelector(".fev-chart")).chart
      .getOption().legend[0].selected.B"""
    assert page.evaluate(hidden) is False
    gone = press("ArrowLeft")
    assert gone["areas"] == []
    assert gone["series"] == before["series"]
    assert page.evaluate(hidden) is False


def test_profile_with_as_many_series_keeps_the_series_order(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    # Two lines plus an area and three lines are both three series. NiceGUI
    # merges them by position then, which would shuffle lines and colors.
    three_lines = {
        "assets": [
            new_asset_row() | {"name": name, "current_value": 50_000.0}
            for name in ("World", "Second")
        ]
    }
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "lines.json").write_text(json.dumps(three_lines))
    (profiles / "range.json").write_text(json.dumps(_SCENARIO_STATE))
    page = _open_state(
        browser, app_url, tmp_path / "state.json", _SCENARIO_STATE
    )

    def load(name: str) -> dict[str, Any]:
        page.get_by_role("button", name="File", exact=True).click()
        page.get_by_label("Saved profiles").click()
        page.get_by_role("option", name=name).click()
        page.get_by_role("button", name="Load").click()
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)
        chart: dict[str, Any] = page.evaluate(_AREA_JS)
        return chart

    lines = load("lines")
    assert lines["series"] == ["line World", "line Second", "line total"]
    assert lines["colors"] == lines["tokens"][:3]
    assert lines["areas"] == []
    ranged = load("range")
    assert ranged["series"] == ["line World", "line total", "custom total"]
    assert ranged["colors"][1] == ranged["tokens"][1]
    assert len(ranged["areas"]) == 1


@pytest.mark.parametrize(
    ("language", "joint"), [("en", "scenario: "), ("de", "Szenario: ")]
)
@pytest.mark.parametrize("width", [1600, 900])
@pytest.mark.spec("SCEN-03")
def test_tooltip_names_the_scenario_with_the_total(
    browser: Browser,
    app_url: str,
    tmp_path: Path,
    language: str,
    joint: str,
    width: int,
) -> None:
    page = _open_state(
        browser,
        app_url,
        tmp_path / "state.json",
        _SCENARIO_STATE | {"language": language},
    )
    page.set_viewport_size({"width": width, "height": 900})
    page.wait_for_timeout(300)
    box = page.locator(".fev-chart").first.bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] * 0.6, box["y"] + 250)
    tooltip = page.locator(".fev-chart").first.locator("> div").last
    expect(tooltip).to_contain_text(joint)

    text = tooltip.inner_text()
    number = r"-?[\d,]+"
    assert re.search(rf"total\s*{number} \({joint}{number}\)$", text.strip())
    assert text.count("total") == text.count("World") == 1
    # Nothing of it is cut off by the frame around the chart.
    page.wait_for_timeout(500)
    tip = tooltip.bounding_box()
    assert tip is not None
    assert tip["x"] >= box["x"] - 1
    assert tip["x"] + tip["width"] <= box["x"] + box["width"] + 1


@pytest.mark.spec("SCEN-08")
def test_a_new_input_moves_a_scenario_value_that_breaks_a_limit(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    state_path = tmp_path / "state.json"
    row = new_asset_row() | {
        "name": "World",
        "current_value": 60_000.0,
        "unrealized_gains": 10_000.0,
        "scenario": {"annual_gain_rate_pct": 9.0, "unrealized_gains": 50_000},
    }
    page = _open_state(browser, app_url, state_path, {"assets": [row]})
    value = page.get_by_label("Current value", exact=True)
    value.fill("30000")
    value.press("Enter")

    def shown(label: str) -> Any:
        slider = page.get_by_role("slider", name=f"{label}: scenario slider")
        cell = page.locator(".fev-scenario").filter(has=slider)
        return cell.locator(".fev-scenario-rate")

    # Gains above the value: the nearest position below it, no error. The
    # rate breaks no limit and keeps its value.
    expect(shown("Unrealized gains")).to_have_text("Scenario: 20,000 EUR")
    expect(shown("Annual gain (%)")).to_have_text("Scenario: 9.0%")
    page.wait_for_timeout(1000)
    expect(page.locator(".q-notification")).to_have_count(0)
    state = json.loads(state_path.read_text())
    assert state["assets"][0]["scenario"] == {
        "annual_gain_rate_pct": 9.0,
        "unrealized_gains": 20_000,
    }


def test_delete_click_right_after_a_value_edit_is_not_lost(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    rows = [new_asset_row() | {"name": name} for name in ("A", "B")]
    page = _open_state(
        browser, app_url, tmp_path / "state.json", {"assets": rows}
    )
    page.get_by_label("Current value").first.fill("5000")
    # The press ends the edit. Hold it like a person does, so that the server
    # answers before the release.
    page.get_by_role("button", name="Delete asset").first.click(delay=150)
    expect(page.locator(".fev-asset")).to_have_count(1)
    expect(page.get_by_label("Name", exact=True)).to_have_value("B")


@pytest.mark.parametrize(
    ("language", "type_label", "income_label"),
    [
        ("en", "Part-time income", "Monthly gross income"),
        ("de", "Teilzeiteinkommen", "Monatseinkommen brutto"),
    ],
)
@pytest.mark.parametrize("width", [1600, 390])
@pytest.mark.spec("JOB-08")
def test_part_time_income_updates_the_chart_and_survives_a_reload(
    browser: Browser,
    app_url: str,
    tmp_path: Path,
    width: int,
    language: str,
    type_label: str,
    income_label: str,
) -> None:
    # Enough savings to stay out of debt, whose limit would hide the income.
    rows = [
        new_asset_row() | {"name": "World", "current_value": 200_000},
        new_asset_row() | {"name": "Job"},
    ]
    (tmp_path / "state.json").write_text(
        json.dumps({"language": language, "assets": rows})
    )
    page = _open(browser, app_url, width)
    total_at_end = """() => getElement(document.querySelector(".fev-chart"))
      .chart.getOption().series.find((s) => s.name === "total")
      .data.at(-1)"""
    row = page.locator(".fev-asset").nth(1)
    row.get_by_role("combobox").click()
    page.get_by_role("option", name=type_label, exact=True).click()
    income = row.get_by_label(income_label, exact=True)
    expect(income).to_have_value("0.00")
    before = page.evaluate(total_at_end)

    income.fill("1200")
    income.press("Enter")
    page.wait_for_function(
        f"(old) => JSON.stringify(({total_at_end})()) !== JSON.stringify(old)",
        arg=before,
    )
    after = page.evaluate(total_at_end)
    cut = page.evaluate(_CUT_LABELS_JS)
    page.reload()
    page.locator(".fev-rail a[aria-current]").wait_for(state="attached")

    assert income_label not in cut
    expect(income).to_have_value("1200.00")
    expect(row.get_by_role("combobox")).to_have_value(type_label)
    assert page.evaluate(total_at_end) == after


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("RET-07", "RET-09")
def test_retirement_answers_fit_on_a_phone(
    browser: Browser, app_url: str, tmp_path: Path, language: str
) -> None:
    (tmp_path / "state.json").write_text(
        json.dumps(_SCENARIO_STATE | {"language": language})
    )
    t = make_translator(language)
    page = _open(browser, app_url, width=390)

    expect(page.get_by_role("heading", name=t("retire.title"))).to_be_visible()
    scenarios = page.locator(".fev-answer-scenario")
    expect(scenarios.first).to_contain_text("/ ", timeout=30_000)
    expect(scenarios.last).to_contain_text("/ ")
    expect(page.get_by_text(t("retire.scenario_note"))).to_be_visible()
    # Screen readers hear which value is the scenario.
    expect(scenarios.first).to_contain_text(t("retire.scenario_label"))
    assert page.evaluate("""() => {
      const answers = document.querySelector(".fev-answers");
      const chart = document.querySelector(".fev-chart");
      const texts = [...answers.querySelectorAll(":scope > div > *")];
      const faded = (line) => getComputedStyle(line.lastElementChild).color
        !== getComputedStyle(line.firstElementChild).color;
      // Caption, answer and note, then caption and answer.
      return texts.length === 5
        && texts.every((text) => text.scrollWidth <= text.clientWidth
          && text.getBoundingClientRect().right <= innerWidth)
        && [...answers.querySelectorAll(".fev-answer-line")].every(faded)
        && answers.getBoundingClientRect().bottom
          <= chart.getBoundingClientRect().top;
    }""")

    # The whole help text fits on the screen.
    heading = page.get_by_role("heading", name=t("retire.title"))
    heading.locator("xpath=following-sibling::i").hover()
    tip = page.get_by_role("tooltip").filter(has_text=t("retire.help"))
    expect(tip).to_be_visible()
    page.wait_for_timeout(500)
    assert tip.evaluate("""(tip) => {
      const box = tip.getBoundingClientRect();
      return box.top >= 0 && box.bottom <= innerHeight
        && tip.scrollHeight <= tip.clientHeight + 1;
    }""")


def _inflation_slider(page: Page, t: Any) -> tuple[Any, Any]:
    """Return the cell of the inflation slider and its thumb."""
    name = t("rate.slider").format(rate=t("profile.inflation"))
    slider = page.get_by_role("slider", name=name)
    return page.locator(".fev-scenario").filter(has=slider), slider


@pytest.mark.spec("SCEN-06")
@pytest.mark.parametrize("width", [1600, 390])
def test_the_bubble_shows_the_scenario_rate(
    browser: Browser, app_url: str, width: int
) -> None:
    page = _open(browser, app_url, width=width)
    cell, slider = _inflation_slider(page, make_translator("en"))
    bubble = cell.locator(".q-slider__label")
    text = bubble.locator(".q-slider__text")
    slider.focus()
    expect(text).to_have_text("2.0%")

    for key, shown in (("End", "7.0%"), ("Home", "-3.0%")):
        page.keyboard.press(key)
        expect(text).to_have_text(shown)
        expect(bubble).to_be_visible()
        page.wait_for_timeout(500)  # The bubble moves with a transition.
        box = text.bounding_box()
        assert box is not None
        # Inside the window and not cut off by an ancestor.
        assert box["x"] >= 0 and box["x"] + box["width"] <= width
        assert text.evaluate(
            """(node) => {
              const box = node.getBoundingClientRect();
              for (let up = node.parentElement; up; up = up.parentElement) {
                if (getComputedStyle(up).overflowX === "visible") continue;
                const clip = up.getBoundingClientRect();
                if (box.left < clip.left || box.right > clip.right)
                  return false;
              }
              return true;
            }"""
        )

    # While the mouse drags, before the release.
    track = cell.locator(".q-slider__track-container").bounding_box()
    assert track is not None
    middle = track["y"] + track["height"] / 2
    page.mouse.move(track["x"] + 2, middle)
    page.mouse.down()
    page.mouse.move(track["x"] + track["width"] * 0.75, middle, steps=5)
    expect(text).to_have_text("4.5%")
    page.mouse.up()
    page.close()


@pytest.mark.spec("SCEN-07")
@pytest.mark.parametrize("touch", [False, True], ids=["mouse", "touch"])
@pytest.mark.parametrize("language", ["en", "de"])
def test_a_click_on_the_reset_label_resets_the_slider(
    browser: Browser,
    app_url: str,
    tmp_path: Path,
    language: str,
    touch: bool,
) -> None:
    state_path = tmp_path / "state.json"
    state_path.write_text(
        json.dumps(
            {
                "language": language,
                "profile": {"scenario": {"average_inflation_rate_pct": 3.0}},
            }
        )
    )
    t = make_translator(language)
    page = browser.new_page(
        viewport={"width": 390 if touch else 1600, "height": 900},
        has_touch=touch,
        is_mobile=touch,
    )
    page.goto(app_url)
    page.locator(".fev-rail a[aria-current]").wait_for(state="attached")
    cell, slider = _inflation_slider(page, t)
    expect(slider).to_have_attribute("aria-valuenow", "60")
    name = t("rate.reset").format(rate=t("profile.inflation"))
    button = page.get_by_role("button", name=name)
    expect(button).to_have_text(t("rate.reset_label"))
    # Label in name: voice control finds the button by what it shows.
    assert t("rate.reset_label").lower() in name.lower()
    expect(button).to_have_attribute("title", name)
    expect(button).to_have_css("cursor", "pointer")

    def saved() -> Any:
        state = json.loads(state_path.read_text())
        return state["profile"]["scenario"]

    # Off center: a press that only moved the slider would miss the
    # entered value. The top
    # pixel row borders the track, so stay just below it.
    if touch:
        button.tap(position={"x": 2, "y": 5})
    else:
        button.click(position={"x": 2, "y": 5})

    expect(slider).to_have_attribute("aria-valuenow", "50")
    expect(cell.locator(".fev-scenario-rate")).to_have_text(
        t("rate.scenario").format(rate="2.0%")
    )
    expect(cell.locator(".q-slider__text")).to_have_text("2.0%")
    page.wait_for_timeout(1000)  # No late slider event moves it again.
    assert slider.get_attribute("aria-valuenow") == "50"
    assert saved() == {}
    page.close()


@pytest.mark.spec("SCEN-07")
@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_the_keyboard_resets_the_slider(
    browser: Browser, app_url: str, tmp_path: Path, key: str
) -> None:
    page = _open(browser, app_url)
    t = make_translator("en")
    _, slider = _inflation_slider(page, t)
    slider.focus()
    page.keyboard.press("End")
    expect(slider).to_have_attribute("aria-valuenow", "100")
    name = t("rate.reset").format(rate=t("profile.inflation"))
    page.get_by_role("button", name=name).focus()
    page.keyboard.press(key)

    expect(slider).to_have_attribute("aria-valuenow", "50")
    page.wait_for_timeout(1000)
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["profile"]["scenario"] == {}
    page.close()


@pytest.mark.spec("SCEN-06")
def test_the_bubble_follows_a_profile_load_and_a_reset(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    (tmp_path / "state.json").write_text(
        json.dumps(
            {"profile": {"scenario": {"average_inflation_rate_pct": 3.0}}}
        )
    )
    page = _open(browser, app_url)
    t = make_translator("en")
    cell, slider = _inflation_slider(page, t)
    text = cell.locator(".q-slider__text")
    expect(text).to_have_text("3.0%")

    def open_file_window() -> None:
        page.get_by_role("button", name=t("nav.file"), exact=True).click()

    open_file_window()
    page.get_by_label(t("file.profile_name")).fill("moved")
    page.get_by_role("button", name=t("file.save"), exact=True).click()
    page.keyboard.press("Escape")

    page.get_by_role("button", name=t("assets.reset"), exact=True).click()
    expect(slider).to_have_attribute("aria-valuenow", "50")
    expect(text).to_have_text("2.0%")

    open_file_window()
    page.get_by_label(t("file.saved_profiles")).click()
    page.get_by_role("option", name="moved").click()
    page.get_by_role("button", name=t("file.load"), exact=True).click()
    expect(slider).to_have_attribute("aria-valuenow", "60")
    expect(text).to_have_text("3.0%")
    page.close()


@pytest.mark.spec("SCEN-09")
@pytest.mark.parametrize("width", [1600, 390])
def test_each_slider_shares_a_row_with_its_input(
    browser: Browser, app_url: str, width: int
) -> None:
    page = _open(browser, app_url, width=width)
    rows = page.evaluate("""() => [...document.querySelectorAll(
        ".fev-params > .fev-scenario")].filter((cell) => cell.offsetParent)
        .map((cell) => {
          const input = cell.previousElementSibling.getBoundingClientRect();
          const box = cell.getBoundingClientRect();
          return [box.left >= input.right, box.top >= input.bottom - 1];
        })""")
    assert len(rows) > 20
    beside, under = width > 560, width <= 560
    assert rows == [[beside, under]] * len(rows)
    # A select, checkbox or note spans both columns.
    assert page.evaluate("""() => [...document.querySelectorAll(
        ".fev-param-wide")].filter((cell) => cell.offsetParent)
        .every((cell) => {
          const grid = cell.parentElement.getBoundingClientRect();
          return cell.getBoundingClientRect().width >= grid.width - 1;
        })""")
    page.close()


@pytest.mark.spec("SCEN-08")
def test_the_payout_start_age_slider_stops_at_the_legal_ages(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    depot = new_asset_row() | {"name": "AVD", "type": "Altersvorsorgedepot"}
    # The payouts go to the ETF.
    rows = [new_asset_row() | {"name": "World"}, depot]
    page = _open_state(
        browser, app_url, tmp_path / "state.json", {"assets": rows}
    )
    slider = page.get_by_role(
        "slider", name="Payout start age (65 to 70): scenario slider"
    )
    cell = page.locator(".fev-scenario").filter(has=slider)
    text = cell.locator(".q-slider__text")
    slider.focus()
    for key, shown in (("End", "70"), ("Home", "65"), ("ArrowRight", "66")):
        page.keyboard.press(key)
        expect(text).to_have_text(shown)
    page.wait_for_timeout(1000)
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["assets"][1]["scenario"] == {"avd_payout_start_age": 66}
    page.close()


@pytest.mark.spec("SCEN-11")
@pytest.mark.parametrize("language", ["en", "de"])
def test_the_tile_reset_clears_only_its_tile(
    browser: Browser, app_url: str, tmp_path: Path, language: str
) -> None:
    state_path = tmp_path / "state.json"
    rows = [
        new_asset_row()
        | {"name": name, "scenario": {"annual_gain_rate_pct": 9.0}}
        for name in ("A", "B")
    ]
    t = make_translator(language)
    page = _open_state(
        browser,
        app_url,
        state_path,
        {
            "language": language,
            "assets": rows,
            "profile": {"scenario": {"average_inflation_rate_pct": 3.0}},
        },
    )
    name = t("tile.reset_scenario_name").format(tile="A")
    button = page.get_by_role("button", name=name)
    expect(button).to_have_text(t("tile.reset_scenario"))
    expect(button).to_be_enabled()
    button.click()
    expect(button).to_be_disabled()
    gain = t("rate.slider").format(rate=t("asset.annual_gain"))
    cell = (
        page.locator(".fev-asset")
        .first.locator(".fev-scenario")
        .filter(has=page.get_by_role("slider", name=gain))
    )
    expect(cell.locator(".q-slider__text")).to_have_text("6.0%")
    page.wait_for_timeout(1000)
    state = json.loads(state_path.read_text())
    assert [row["scenario"] for row in state["assets"]] == [
        {},
        {"annual_gain_rate_pct": 9.0},
    ]
    assert state["profile"]["scenario"] == {"average_inflation_rate_pct": 3.0}
    profile = t("tile.reset_scenario_name").format(tile=t("profile.section"))
    expect(page.get_by_role("button", name=profile)).to_be_enabled()
    pension = t("tile.reset_scenario_name").format(tile=t("pension.section"))
    expect(page.get_by_role("button", name=pension)).to_be_disabled()
    page.close()


#: Reads how far the inputs frame is scrolled.
_INPUTS_TOP_JS = "document.querySelector('.fev-inputs').scrollTop"


@pytest.mark.parametrize(
    ("button", "index"),
    [("Include in forecast", -1), ("Delete asset", 2), ("Add asset", -1)],
)
def test_buttons_in_the_inputs_keep_the_scroll_position(
    browser: Browser, app_url: str, button: str, index: int
) -> None:
    page = _open(browser, app_url)
    page.wait_for_timeout(300)
    page.locator(".fev-inputs").evaluate(
        "frame => { window.jumps = [];"
        " frame.addEventListener('scroll', () => window.jumps.push(1)); }"
    )
    # Picking a type from the menu is what used to set up the jump.
    page.get_by_role("button", name="Add asset").click()
    expect(page.locator(".fev-asset")).to_have_count(5)
    page.locator(".fev-asset").last.get_by_label("Type").click()
    page.get_by_role("option", name="Part-time income").click()
    # The rows are built again for the new type.
    expect(
        page.get_by_label("Monthly gross income", exact=True)
    ).to_have_count(1)
    target = page.get_by_role("button", name=button).nth(index)
    target.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    before = page.evaluate(_INPUTS_TOP_JS)
    assert before > 0
    page.evaluate("window.jumps = []")

    target.click()
    page.wait_for_timeout(800)

    assert page.evaluate("window.jumps") == []
    assert page.evaluate(_INPUTS_TOP_JS) == before
    page.close()


#: Reads the colors of the living-costs chart next to the active tokens.
_SOURCE_COLORS_JS = """() => {
  const element = document.querySelectorAll(".fev-chart")[1];
  const { series, legend } = getElement(element).chart.getOption();
  const style = getComputedStyle(document.body);
  const token = (name) => style.getPropertyValue(name).trim();
  return {
    names: series.map((one) => one.name),
    actual: series.map((one) => one.itemStyle.color),
    expected: series.map((one) => token(one.colorToken)),
    selected: legend[0].selected,
  };
}"""

_COSTS_STATE: dict[str, Any] = {
    "assets": [
        new_asset_row()
        | {"name": "Savings", "type": "Cash", "current_value": 60_000.0}
    ],
    "profile": {"current_age_years": 60, "retirement_age": 62, "end_age": 80},
    "withdrawal": {
        "monthly_withdrawal": 1_000.0,
        "state_pension_current_monthly_amount": 500.0,
    },
}


@pytest.mark.spec("FLOW-04", "FLOW-10")
def test_living_costs_chart_keeps_the_colors_of_its_sources(
    browser: Browser, app_url: str, tmp_path: Path
) -> None:
    page = _open_state(browser, app_url, tmp_path / "state.json", _COSTS_STATE)

    def check(dark: bool) -> dict[str, Any]:
        _assert_chart_matches_scheme(page, dark=dark)
        colors: dict[str, Any] = page.evaluate(_SOURCE_COLORS_JS)
        assert colors["actual"] == colors["expected"]
        assert all(colors["expected"])
        return colors

    dark = check(dark=True)
    assert dark["names"] == [
        "State pension",
        "Cash",
        "Borrowed",
        "Net withdrawal",
        "Needed in total",
    ]
    page.emulate_media(color_scheme="light")
    light = check(dark=False)
    assert light["actual"] != dark["actual"]

    # Another set of sources replaces the chart options; the colors stay.
    withdrawal = page.get_by_label("Monthly withdrawal (net)", exact=True)
    withdrawal.fill("500")
    withdrawal.press("Enter")
    page.wait_for_timeout(500)
    fewer = check(dark=False)
    assert "Borrowed" not in fewer["names"]
    colors = dict(zip(light["names"], light["actual"], strict=True))
    for name, color in zip(fewer["names"], fewer["actual"], strict=True):
        assert color == colors[name]


@pytest.mark.parametrize("width", [390, 1600, 2560])
@pytest.mark.spec("FLOW-13")
def test_the_tables_of_a_year_stand_below_each_other(
    browser: Browser, app_url: str, tmp_path: Path, width: int
) -> None:
    inheritance = new_asset_row() | {
        "name": "Aunt",
        "type": "Inheritance",
        "inheritance_gross_amount": 50_000.0,
        "inheritance_age": 62,
    }
    # Interest above the allowance has a tax, so the table of extras shows too.
    cash = new_asset_row() | {
        "name": "Savings",
        "type": "Cash",
        "current_value": 200_000.0,
        "annual_gain_rate_pct": 3.0,
    }
    state = _COSTS_STATE | {"assets": [cash, inheritance]}
    (tmp_path / "state.json").write_text(json.dumps(state))
    page = _open(browser, app_url, width)
    details = page.locator(".fev-sums")
    expect(details.locator(".fev-check")).to_be_visible()

    # Breakdown, extras, the one-time payment and the yearly check.
    tables = details.locator(".fev-sum")
    expect(tables).to_have_count(4)
    expect(details.locator(".fev-cashflow-payments .fev-sum")).to_have_count(1)
    expect(details.locator(".fev-cashflow-check .fev-sum")).to_have_count(1)
    blocks = [*tables.all(), details.locator(".fev-check")]
    boxes = [block.bounding_box() for block in blocks]
    for above, below in itertools.pairwise(boxes):
        assert above and below
        assert below["y"] >= above["y"] + above["height"]
    # The column is capped, so that amounts stay close to their labels.
    column = details.bounding_box()
    assert column and column["width"] <= 560


@pytest.mark.parametrize("width", [390, 1600])
@pytest.mark.spec("FLOW-07")
def test_a_click_on_a_bar_shows_its_year(
    browser: Browser, app_url: str, tmp_path: Path, width: int
) -> None:
    (tmp_path / "state.json").write_text(json.dumps(_COSTS_STATE))
    page = _open(browser, app_url, width)
    chart = page.locator(".fev-chart").nth(1)
    chart.scroll_into_view_if_needed()
    page.wait_for_timeout(1200)  # the entry animation of the bars
    x, y = page.evaluate("""() => {
      const chart = getElement(document.querySelectorAll(".fev-chart")[1])
        .chart;
      return chart.convertToPixel("grid", ["70", 200]);
    }""")
    chart.click(position={"x": x, "y": y})
    expect(page.get_by_text("Total at 70 years, 11 months")).to_be_visible()
    expect(page.locator(".fev-tip")).to_contain_text("Age 70")
    expect(page.locator(".fev-tip")).to_contain_text("State pension")

    # The select box does the same with the keyboard.
    page.get_by_role("combobox", name="Year in detail").focus()
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.get_by_text("Total at 71 years, 11 months")).to_be_visible()
    overflow = page.evaluate(
        "document.documentElement.scrollWidth - innerWidth"
    )
    assert overflow <= 0


#: The four blocks of the outputs with the frame and the panel behind them.
_OUTPUT_BLOCKS_JS = """() => {
  const blocks = [...document.querySelectorAll(".fev-output")];
  const paint = (element) => {
    const style = getComputedStyle(element);
    return { background: style.backgroundColor,
      border: parseFloat(style.borderTopWidth) && style.borderTopColor };
  };
  const box = (element) => {
    const { top, bottom, left, right } = element.getBoundingClientRect();
    return { top, bottom, left, right };
  };
  return {
    titles: blocks.map((block) =>
      block.querySelector("[role=heading]").textContent),
    behind: paint(document.querySelector(".fev-lab")).background,
    frame: paint(blocks[0].parentElement).background,
    input: paint(document.querySelector(".fev-inputs > .q-card")),
    paints: blocks.map(paint),
    boxes: blocks.map(box),
    table: paint(document.querySelector(".fev-output .q-table__container")),
    tableBox: box(document.querySelector(".fev-output .q-table__container")),
  };
}"""


@pytest.mark.parametrize("width", [390, 1280, 1920])
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.spec("UI-10")
def test_each_output_block_stands_on_its_own_card(
    browser: Browser,
    app_url: str,
    scheme: Literal["light", "dark"],
    width: int,
) -> None:
    page = _open(browser, app_url, width)
    page.emulate_media(color_scheme=scheme)
    page.wait_for_timeout(400)
    seen = page.evaluate(_OUTPUT_BLOCKS_JS)

    assert seen["titles"] == [
        "Forecast chart",
        "Who pays for my living costs?",
        "Year in detail",
        "Yearly table",
    ]
    # The frame lets the panel show through; the cards do not.
    assert seen["frame"] == "rgba(0, 0, 0, 0)"
    for paint in seen["paints"]:
        assert paint == seen["input"]  # one system with the input cards
        assert paint["background"] != seen["behind"]
        assert paint["border"] not in (0, paint["background"], seen["behind"])
    for above, below in itertools.pairwise(seen["boxes"]):
        assert below["top"] - above["bottom"] >= 8
        assert below["left"] == above["left"]
    # No box in a box: the table has no frame, and stays inside its card.
    assert seen["table"]["border"] == 0
    assert seen["tableBox"]["right"] <= seen["boxes"][-1]["right"]


@pytest.mark.spec("UI-10")
def test_the_age_axis_stays_in_view_on_a_laptop(
    browser: Browser, app_url: str
) -> None:
    page = _open(browser, app_url, 1280)
    chart = page.locator(".fev-chart").first.bounding_box()
    assert chart
    assert chart["height"] == 500
    # Where the chart ended before the outputs had cards.
    assert chart["y"] + chart["height"] <= 800
