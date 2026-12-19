"""A damaged profile or autosave file must not cost the user their inputs.

These tests build the real page in a headless NiceGUI client, so the loading,
the widgets, the forecast and the autosave run together.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from nicegui import Client

from finev.ui import _WealthPage
from finev.ui_state import default_asset_rows, default_profile_state

_DAMAGED = {
    "bound": '{"profile": {"average_inflation_rate_lower_pct": "abc"}}',
    "number": '{"profile": {"annual_income": "abc"}}',
    "infinite": '{"profile": {"annual_income": 1e999}}',
    "infinite-age": '{"profile": {"end_age": 1e999}}',
    "withdrawal": '{"withdrawal": {"monthly_withdrawal": "abc"}}',
    "asset-number": '{"assets": [{"current_value": "abc"}]}',
    "asset-list": '{"assets": [{"current_value": [1]}]}',
    "assets-type": '{"assets": {"name": "ETF"}}',
    "asset-type": '{"assets": ["ETF"]}',
    "profile-type": '{"profile": [1]}',
    "not-json": '{"profile": ',
    "not-an-object": "[1, 2]",
    "not-utf8": b"\xff\xfe",
}

_damaged = pytest.mark.parametrize(
    "content", _DAMAGED.values(), ids=_DAMAGED.keys()
)


def _write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        content if isinstance(content, bytes) else content.encode()
    )


@pytest.fixture
def state_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Point the app at an isolated autosave file and profile folder."""
    path = tmp_path / "state.json"
    monkeypatch.setenv("WEALTH_APP_STATE_PATH", str(path))
    monkeypatch.setenv("WEALTH_APP_PROFILES_DIR", str(tmp_path / "profiles"))
    return path


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    """Capture the notifications as ``(text, type)``."""
    records: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "finev.ui.ui.notify",
        lambda message, **kwargs: records.append(
            (message, kwargs.get("type"))
        ),
    )
    return records


def _on_page(check: Callable[[_WealthPage], None]) -> None:
    """Build the page and run ``check`` on it."""

    async def build() -> None:
        with Client(lambda: None, request=None):
            page = _WealthPage()
            page.build()
            check(page)

    asyncio.run(build())


def _edit_income(page: _WealthPage, income: int) -> None:
    page.annual_income.value = income
    page._commit_profile_edit(income)


def _saved_income(state_file: Path) -> float:
    income: float = json.loads(state_file.read_text())["profile"][
        "annual_income"
    ]
    return income


@_damaged
def test_failed_profile_load_keeps_inputs_and_autosave(
    state_file: Path,
    messages: list[tuple[str, Any]],
    caplog: pytest.LogCaptureFixture,
    content: str | bytes,
) -> None:
    _write(state_file.parent / "profiles" / "broken.json", content)

    def check(page: _WealthPage) -> None:
        page.add_asset_row()
        _edit_income(page, 51_000)
        before = page._state_snapshot()
        saved = state_file.read_text()
        page._refresh_profile_options(select="broken")
        messages.clear()

        page.load_profile()

        assert page._state_snapshot() == before
        assert state_file.read_text() == saved
        ((text, kind),) = messages
        assert text.startswith("Failed to load profile 'broken': ")
        assert kind == "negative"
        assert any(r.levelno == logging.ERROR for r in caplog.records)

        _edit_income(page, 52_000)
        assert _saved_income(state_file) == 52_000

    _on_page(check)


def test_failure_while_showing_a_profile_restores_the_inputs(
    state_file: Path,
    messages: list[tuple[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write(
        state_file.parent / "profiles" / "other.json",
        '{"profile": {"annual_income": 1}, "assets": [{"name": "Other"}]}',
    )

    def check(page: _WealthPage) -> None:
        _edit_income(page, 51_000)
        before = page._state_snapshot()
        page._refresh_profile_options(select="other")
        render = page.render_asset_rows
        calls: list[int] = []

        def fail_once() -> None:
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")
            render()

        monkeypatch.setattr(page, "render_asset_rows", fail_once)
        messages.clear()

        page.load_profile()

        assert len(calls) == 2
        assert page._state_snapshot() == before
        assert messages == [
            ("Failed to load profile 'other': boom", "negative")
        ]
        _edit_income(page, 52_000)
        assert _saved_income(state_file) == 52_000

    _on_page(check)


def test_failed_reset_does_not_stop_autosave(
    state_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def check(page: _WealthPage) -> None:
        def fail() -> None:
            raise RuntimeError("boom")

        with monkeypatch.context() as patch:
            patch.setattr(page, "render_asset_rows", fail)
            with pytest.raises(RuntimeError, match="boom"):
                page.reset_state()

        _edit_income(page, 52_000)
        assert _saved_income(state_file) == 52_000

    _on_page(check)


@_damaged
def test_app_starts_with_defaults_and_keeps_a_damaged_autosave(
    state_file: Path,
    messages: list[tuple[str, Any]],
    content: str | bytes,
) -> None:
    _write(state_file, content)
    backup = state_file.with_name("state.damaged.json")
    raw = state_file.read_bytes()

    def check(page: _WealthPage) -> None:
        assert page.asset_rows == default_asset_rows()
        assert page.profile_state == default_profile_state()
        ((text, kind),) = messages
        assert text.startswith("Failed to load the autosaved inputs: ")
        assert str(backup) in text
        assert kind == "negative"
        assert backup.read_bytes() == raw

        _edit_income(page, 52_000)
        assert _saved_income(state_file) == 52_000

    _on_page(check)


def test_damaged_autosave_message_uses_the_saved_language(
    state_file: Path, messages: list[tuple[str, Any]]
) -> None:
    _write(
        state_file, '{"language": "de", "profile": {"annual_income": "abc"}}'
    )

    def check(page: _WealthPage) -> None:
        assert page.language == "de"
        assert messages[0][0].startswith(
            "Die automatisch gespeicherten Eingaben konnten nicht geladen "
        )

    _on_page(check)


def test_autosave_that_cannot_be_kept_is_reported(
    state_file: Path,
    messages: list[tuple[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write(state_file, "[]")

    def fail() -> Path:
        raise PermissionError("denied")

    monkeypatch.setattr("finev.ui._set_aside_cached_state", fail)

    def check(_page: _WealthPage) -> None:
        assert "could not be kept: denied" in messages[0][0]

    _on_page(check)
