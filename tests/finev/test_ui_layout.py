"""Structure tests for the full page build (headless, no browser)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from nicegui import Client
from nicegui.element import Element

from finev.ui import build_wealth_page


@pytest.fixture(params=["en", "de"])
def elements(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> list[Element]:
    """Build the page in one language and return its elements."""
    state = tmp_path / "state.json"
    state.write_text(f'{{"language": "{request.param}"}}')
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(state))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))

    async def build() -> list[Element]:
        client = Client(build_wealth_page, request=None)
        with client:
            build_wealth_page()
        return list(client.elements.values())

    return asyncio.run(build())


def _with_class(elements: list[Element], name: str) -> list[Element]:
    return [element for element in elements if name in element.classes]


def _texts(element: Element) -> list[str]:
    return [
        text
        for child in element.descendants()
        if (text := getattr(child, "text", None))
    ]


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
