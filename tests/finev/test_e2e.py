"""End-to-end tests for the runnable entry points.

These exercise the exact code paths invoked by ``mise run run`` and
``mise run app`` — running ``python -m finev.cli`` and ``python -m finev.app``
as real subprocesses through their ``__main__`` guards — rather than calling the
functions in-process. They are the closest automated equivalent of a developer
typing the two ``mise`` commands.
"""

from __future__ import annotations

import os
import re
import shlex
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

#: Generous ceilings: the forecast itself is fast, but a cold subprocess start
#: (interpreter + imports, and the NiceGUI server boot) needs headroom on a
#: loaded CI machine.
_CLI_TIMEOUT_S = 60
_APP_BOOT_TIMEOUT_S = 40
_APP_SHUTDOWN_TIMEOUT_S = 10
_BROWSER_TIMEOUT_S = 10

#: On macOS and Windows Python finds the real browser without ``PATH``.
_needs_linux = pytest.mark.skipif(
    sys.platform != "linux", reason="could open the real browser"
)


def _free_port() -> int:
    """Reserve a currently-free localhost TCP port and return its number.

    The socket is closed before returning, so another process could take the
    port. The app then moves on to the next free one, which is why the tests
    read the URL from its output instead of assuming this port.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _empty_path(tmp_path: Path) -> str:
    """Return a ``PATH`` without programs, so no real browser is found."""
    directory = tmp_path / "empty"
    directory.mkdir()
    return str(directory)


def _isolated_env(tmp_path: Path, **overrides: str) -> dict[str, str]:
    """Copy the environment and point persisted state at a temp directory.

    Keeps the subprocess from touching the repo's real autosave cache or
    profiles directory, and from opening a browser.
    """
    env = os.environ.copy()
    # NiceGUI's ui.run switches to screen-test mode when PYTEST_CURRENT_TEST is
    # set; drop it so the subprocess behaves like a real ``mise run`` launch.
    env.pop("PYTEST_CURRENT_TEST", None)
    env["WEALTH_APP_STATE_PATH"] = str(tmp_path / "state.json")
    env["WEALTH_APP_PROFILES_DIR"] = str(tmp_path / "profiles")
    env["WEALTH_APP_OPEN_BROWSER"] = "0"
    env.update(overrides)
    return env


@contextmanager
def _running_app(tmp_path: Path, **env: str) -> Iterator[str]:
    """Run ``python -m finev.app`` and yield the one URL it prints.

    Args:
        tmp_path: Directory for the app's state and its output.
        **env: Environment variables to set on top of the isolated ones.

    Yields:
        The printed URL, once the page behind it answers.
    """
    log = tmp_path / "app.log"
    with log.open("w") as out:
        proc = subprocess.Popen(
            [sys.executable, "-m", "finev.app"],
            stdout=out,
            stderr=subprocess.STDOUT,
            env=_isolated_env(tmp_path, **env),
            cwd=Path(__file__).resolve().parents[2],
        )
    try:
        deadline = time.monotonic() + _APP_BOOT_TIMEOUT_S
        while True:
            output = log.read_text()
            assert proc.poll() is None, f"app exited early:\n{output}"
            assert time.monotonic() < deadline, f"app not ready:\n{output}"
            urls = re.findall(r"https?://[^\s,]+", output)
            if urls and output.endswith("\n"):
                assert len(urls) == 1, output
                try:
                    _read_page(urls[0])
                    break
                except OSError:
                    pass
            time.sleep(0.1)
        yield urls[0]
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=_APP_SHUTDOWN_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def _read_page(url: str) -> str:
    """Return the body of the page, which must answer with status 200."""
    with urllib.request.urlopen(url, timeout=5) as response:
        assert response.status == 200
        return str(response.read().decode("utf-8", "replace"))


@pytest.mark.e2e
def test_cli_entrypoint_prints_forecast(tmp_path: Path) -> None:
    """``python -m finev.cli`` (i.e. ``mise run run``) prints the forecast."""
    result = subprocess.run(
        [sys.executable, "-m", "finev.cli"],
        capture_output=True,
        text=True,
        timeout=_CLI_TIMEOUT_S,
        env=_isolated_env(tmp_path),
        cwd=Path(__file__).resolve().parents[2],
    )

    assert result.returncode == 0, result.stderr
    # The default scenario's assets and the summary columns are all printed.
    for token in ("ETF MSCI World", "Notgroschen", "total", "EUR"):
        assert token in result.stdout
    # The header plus one row per age-year (30→100 inclusive) is a lot of rows.
    assert len(result.stdout.strip().splitlines()) > 60


@pytest.mark.e2e
def test_app_entrypoint_serves_the_page(tmp_path: Path) -> None:
    """``python -m finev.app`` (i.e. ``mise run app``) boots and serves ``/``."""
    with _running_app(tmp_path, WEALTH_APP_PORT=str(_free_port())) as url:
        body = _read_page(url)

    # A successful 200 means the page builder (build_wealth_page) ran without
    # raising; the NiceGUI bootstrap and the app title confirm it is our app.
    assert "nicegui" in body.lower()
    assert "Financial Escape Velocity" in body


@pytest.mark.spec("UI-07", "UI-08")
@pytest.mark.e2e
@_needs_linux
def test_app_opens_its_single_url_when_the_first_port_is_busy(
    tmp_path: Path,
) -> None:
    """The one printed URL is the new instance, and the browser opens it."""
    opened = tmp_path / "opened.txt"
    browser = tmp_path / "browser.sh"
    browser.write_text(
        f'#!/bin/sh\nprintf "%s\\n" "$1" >> {shlex.quote(str(opened))}\n'
    )
    browser.chmod(0o755)
    with socket.create_server(("127.0.0.1", 0)) as busy:
        busy_port = busy.getsockname()[1]
        with _running_app(
            tmp_path,
            WEALTH_APP_PORT=str(busy_port),
            WEALTH_APP_OPEN_BROWSER="1",
            BROWSER=f"{shlex.quote(str(browser))} %s",
            PATH=_empty_path(tmp_path),
        ) as url:
            deadline = time.monotonic() + _BROWSER_TIMEOUT_S
            while not (opened.exists() and opened.read_text()):
                assert time.monotonic() < deadline, "browser never opened"
                time.sleep(0.1)
            body = _read_page(url)

    port = int(url.removeprefix("http://127.0.0.1:"))
    assert busy_port < port < busy_port + 50
    assert opened.read_text().splitlines() == [f"{url}/"]
    assert "Financial Escape Velocity" in body


@pytest.mark.spec("UI-07")
@pytest.mark.e2e
@_needs_linux
def test_app_keeps_running_when_no_browser_can_be_opened(
    tmp_path: Path,
) -> None:
    """The page still answers after the attempt to open a browser failed."""
    with _running_app(
        tmp_path,
        WEALTH_APP_PORT=str(_free_port()),
        WEALTH_APP_OPEN_BROWSER="1",
        BROWSER="",
        PATH=_empty_path(tmp_path),
    ) as url:
        # NiceGUI makes the attempt within 0.1 s of the port being open.
        time.sleep(1)
        assert "Financial Escape Velocity" in _read_page(url)
