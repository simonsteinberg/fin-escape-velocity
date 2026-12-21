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
from nicegui import Client, context

from finev.ui import _WealthPage
from finev.ui_state import default_asset_rows, default_profile_state

_DAMAGED = {
    "slider": '{"profile": {"average_inflation_rate_slider": "abc"}}',
    "scenario": '{"profile": {"scenario": {"retirement_age": "abc"}}}',
    "scenario-type": '{"assets": [{"scenario": [1]}]}',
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
    "deeply-nested": "[" * 200_000,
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


@pytest.fixture(autouse=True)
def _no_unseen_notices(monkeypatch: pytest.MonkeyPatch) -> None:
    """Headless pages never connect, so drop what they leave behind."""
    monkeypatch.setattr("finev.ui._unseen_notices", [])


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
@pytest.mark.spec("SAVE-01")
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
        assert "abc" not in caplog.text

        _edit_income(page, 52_000)
        assert _saved_income(state_file) == 52_000

    _on_page(check)


@pytest.mark.spec("SAVE-01")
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
    caplog: pytest.LogCaptureFixture,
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
        assert "abc" not in caplog.text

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


def _use_every_save(page: _WealthPage) -> None:
    """Trigger everything that writes or deletes the autosave file."""
    _edit_income(page, 52_000)
    page.cycle_color_scheme()
    page.set_log_scale(True)
    page.set_language("de")
    page.reset_state()
    page.add_asset_row()
    page.remove_asset_row(0)


def test_damaged_autosave_that_cannot_be_renamed_is_never_overwritten(
    state_file: Path,
    messages: list[tuple[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = '{"profile": {"annual_income": "abc", "end_age": 91}}'
    _write(state_file, content)

    def fail(_self: Path, _target: Path) -> Path:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "replace", fail)

    def check(page: _WealthPage) -> None:
        assert "could not be kept: denied" in messages[0][0]
        assert "Autosave is off" in messages[0][0]
        _use_every_save(page)
        assert page.language == "en"
        assert state_file.read_text() == content

    _on_page(check)
    assert [path.name for path in state_file.parent.iterdir()] == [
        "state.json"
    ]


def test_unreadable_autosave_is_neither_moved_nor_overwritten(
    state_file: Path,
    messages: list[tuple[str, Any]],
) -> None:
    content = '{"profile": {"annual_income": 51000}}'
    _write(state_file, content)
    state_file.chmod(0o200)

    def check(page: _WealthPage) -> None:
        assert "could not be read: " in messages[0][0]
        assert "Autosave is off" in messages[0][0]
        assert "damaged" not in messages[0][0]
        _use_every_save(page)

    _on_page(check)
    state_file.chmod(0o600)
    assert state_file.read_text() == content
    assert [path.name for path in state_file.parent.iterdir()] == [
        "state.json"
    ]


def test_state_path_that_is_a_folder_is_not_moved(
    state_file: Path, messages: list[tuple[str, Any]]
) -> None:
    _write(state_file / "other.txt", "keep")

    def check(page: _WealthPage) -> None:
        assert "could not be read: " in messages[0][0]
        _use_every_save(page)

    _on_page(check)
    assert (state_file / "other.txt").read_text() == "keep"


def test_every_damaged_autosave_is_kept(
    state_file: Path, messages: list[tuple[str, Any]]
) -> None:
    for content in ("[1]", "[2]", "[3]"):
        _write(state_file, content)
        _on_page(lambda _page: None)

    assert [
        state_file.with_name(f"state.damaged{number}.json").read_text()
        for number in ("", "-2", "-3")
    ] == ["[1]", "[2]", "[3]"]


def test_profile_loads_when_there_are_no_rows(
    state_file: Path, messages: list[tuple[str, Any]]
) -> None:
    _write(
        state_file.parent / "profiles" / "good.json",
        '{"profile": {"annual_income": 1}, "assets": [{"name": "Other"}]}',
    )

    def check(page: _WealthPage) -> None:
        while page.asset_rows:
            page.remove_asset_row(0)
        page._refresh_profile_options(select="good")

        page.load_profile()

        assert messages[-1] == ("Loaded profile 'good'.", "positive")
        assert [row["name"] for row in page.asset_rows] == ["Other"]

    _on_page(check)


def test_state_without_rows_is_not_damaged(
    state_file: Path, messages: list[tuple[str, Any]]
) -> None:
    content = '{"profile": {"annual_income": 51000}, "assets": []}'
    _write(state_file, content)
    _write(state_file.parent / "profiles" / "empty.json", content)

    def check(page: _WealthPage) -> None:
        assert messages == [("At least one asset is required", "negative")]
        assert page.asset_rows == []
        assert page.annual_income.value == 51_000
        assert state_file.read_text() == content

        page.add_asset_row()
        assert _saved_income(state_file) == 51_000

        page._refresh_profile_options(select="empty")
        page.load_profile()
        assert page.asset_rows == []
        assert messages[-1] == ("Loaded profile 'empty'.", "positive")

    _on_page(check)


@pytest.mark.parametrize(
    "content",
    [
        '{"profile": {"end_age": 100000}}',
        '{"assets": [{"current_value": 1e308, "annual_gain_rate_pct": 900}]}',
        '{"assets": [{"current_value": 1, "annual_gain_rate_pct": 1e300}]}',
        '{"profile": {"average_inflation_rate_pct": 1e300}}',
        '{"withdrawal": {"monthly_withdrawal": 1e308}}',
        f'{{"profile": {{"end_age": {10**400}}}}}',
    ],
)
def test_too_large_values_give_a_message(
    state_file: Path, messages: list[tuple[str, Any]], content: str
) -> None:
    profile = state_file.parent / "profiles" / "large.json"
    _write(profile, content)

    def load(page: _WealthPage) -> None:
        page._refresh_profile_options(select="large")
        page.load_profile()
        assert any(kind == "negative" for _text, kind in messages)
        messages.clear()
        page.export_forecast_csv()

    _on_page(load)
    messages.clear()
    _write(state_file, content)

    def start(_page: _WealthPage) -> None:
        assert any(kind == "negative" for _text, kind in messages)

    _on_page(start)
    kept = [path.read_text() for path in state_file.parent.glob("state*")]
    assert content in kept


def test_notice_waits_for_a_page_that_connects(
    state_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    notices: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "finev.ui.ui.notify",
        lambda message, **kwargs: notices.append(
            {"message": message, **kwargs}
        ),
    )
    _write(state_file, "[]")
    _on_page(lambda _page: None)  # for example a health check
    assert len(notices) == 1

    def connect(_page: _WealthPage) -> None:
        assert len(notices) == 2
        assert notices[1]["message"] == notices[0]["message"]
        assert notices[1]["timeout"] == 0
        assert notices[1]["actions"][0]["label"] == "Close"
        for handler in context.client.connect_handlers:
            handler()

    _on_page(connect)
    _on_page(lambda _page: None)
    assert len(notices) == 2
