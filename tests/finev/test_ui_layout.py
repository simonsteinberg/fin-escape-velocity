"""Structure tests for the full page build (headless, no browser)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from nicegui import Client, ui
from nicegui.element import Element

from finev.i18n import translate
from finev.ui import build_wealth_page
from finev.ui_state import new_asset_row


def _build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, state: dict[str, object]
) -> list[Element]:
    """Build the page from a saved state and return its elements."""
    path = tmp_path / "state.json"
    path.write_text(json.dumps(state))
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(path))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))

    async def build() -> list[Element]:
        client = Client(build_wealth_page, request=None)
        with client:
            build_wealth_page()
        return list(client.elements.values())

    return asyncio.run(build())


@pytest.fixture(params=["en", "de"])
def elements(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> list[Element]:
    """Build the page in one language and return its elements."""
    return _build(monkeypatch, tmp_path, {"language": request.param})


def _with_class(elements: list[Element], name: str) -> list[Element]:
    return [element for element in elements if name in element.classes]


def _texts(element: Element) -> list[str]:
    return [
        text
        for child in element.descendants()
        if (text := getattr(child, "text", None))
    ]


@pytest.mark.spec("UI-02")
def test_rail_links_every_section_in_page_order(
    elements: list[Element],
) -> None:
    links = [element for element in elements if element.tag == "a"]
    sections = _with_class(elements, "fev-section")

    assert len(sections) == 5
    assert [link.props["href"] for link in links] == [
        f"#{section.html_id}" for section in sections
    ]
    # Each link is named after the heading of the section it opens.
    for link, section in zip(links, sections, strict=True):
        assert _texts(link)[0] == _texts(section)[0]


def test_menu_button_controls_the_rail(elements: list[Element]) -> None:
    (menu,) = _with_class(elements, "fev-menu")
    (rail,) = _with_class(elements, "fev-rail")
    assert menu.props["aria-controls"] == rail.html_id


def test_icon_only_buttons_have_accessible_names(
    elements: list[Element],
) -> None:
    icon_only = [
        element
        for element in elements
        if element.tag == "q-btn" and not element.props.get("label")
    ]
    assert icon_only
    assert all(button.props.get("aria-label") for button in icon_only)


def test_content_keeps_the_configured_max_width(
    elements: list[Element],
) -> None:
    (content,) = _with_class(elements, "fev-content")
    assert content.style["max-width"] == "1600px"


@pytest.mark.parametrize("payout", ["monthly", "lump_sum"])
def test_depot_groups_rank_below_the_panel_titles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, payout: str
) -> None:
    depot = {"type": "Altersvorsorgedepot", "avd_payout_option": payout}
    page = _build(monkeypatch, tmp_path, {"assets": [new_asset_row() | depot]})

    # The last one belongs to the chart.
    *groups, _ = _with_class(page, "fev-subheading")
    assert [getattr(group, "text", None) for group in groups] == [
        "State subsidy",
        "Payout phase",
    ]
    assert {group.props["aria-level"] for group in groups} == {"3"}
    titles = _with_class(page, "fev-heading")
    assert {title.props["aria-level"] for title in titles} == {"2"}


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.spec("UI-03", "UI-06")
def test_disclaimer_is_shown_with_the_forecast_and_in_about(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, language: str
) -> None:
    page = _build(monkeypatch, tmp_path, {"language": language})

    notice = translate("disclaimer.notice", language)
    (section,) = [
        element
        for element in _with_class(page, "fev-section")
        if notice in _texts(element)
    ]
    assert _texts(section)[0] == translate("forecast.chart", language)

    about = translate("disclaimer.about", language)
    dialogs = [element for element in page if isinstance(element, ui.dialog)]
    assert sum(about in _texts(dialog) for dialog in dialogs) == 1
