"""Wealth forecast NiceGUI application entrypoint."""

from __future__ import annotations

import errno
import os
import socket

from nicegui import ui

from finev.ui import build_wealth_page
from finev.ui_view import favicon_svg

#: Loopback only: one URL to print and open, and WSL2 forwards it to Windows.
_HOST = "127.0.0.1"


def register_routes() -> None:
    """Register wealth forecast page routes."""

    @ui.page("/")
    def index_page() -> None:
        """Render the main wealth forecast page."""
        build_wealth_page()


def _candidate_ports(start_port: int, max_attempts: int) -> list[int]:
    """Build a list of candidate ports starting from the given port.

    Args:
        start_port: Port number to start searching from.
        max_attempts: Maximum number of ports to try.

    Returns:
        List of candidate ports to try.
    """
    return [start_port + offset for offset in range(max_attempts)]


def _first_free_port(ports: list[int]) -> int:
    """Return the first port the server can listen on.

    The check comes before ``ui.run`` because uvicorn exits the process on a
    busy port, so there is no exception to retry on. Another process could
    still take the port in the short time until the server binds it.

    Args:
        ports: Ports to try, in order.

    Returns:
        The first port that is free on the loopback address.

    Raises:
        RuntimeError: If every port is in use.
    """
    for port in ports:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if os.name == "posix":
                # Like the server's own socket: ignore old connections in
                # TIME_WAIT, so that a quick restart keeps its port. On
                # Windows the option would allow sharing a port in use.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((_HOST, port))
            except OSError as exc:
                if exc.errno != errno.EADDRINUSE:
                    raise
                continue
            return port
    raise RuntimeError(
        "No available port found starting at "
        f"{ports[0]} after {len(ports)} attempts."
    )


def _should_open_browser() -> bool:
    """Read ``WEALTH_APP_OPEN_BROWSER``: 1 (default) opens it, 0 does not."""
    value = os.getenv("WEALTH_APP_OPEN_BROWSER", "1")
    if value not in {"0", "1"}:
        raise ValueError("WEALTH_APP_OPEN_BROWSER must be 0 or 1")
    return value == "1"


def main() -> None:
    """Launch the wealth forecast server and open it in the browser."""
    register_routes()
    port_value = os.getenv("WEALTH_APP_PORT", "8081")
    try:
        base_port = int(port_value)
    except ValueError as exc:
        raise ValueError("WEALTH_APP_PORT must be an integer") from exc
    if base_port <= 0:
        raise ValueError("WEALTH_APP_PORT must be a positive integer")
    ui.run(
        host=_HOST,
        port=_first_free_port(_candidate_ports(base_port, max_attempts=50)),
        title="Financial Escape Velocity - Wealth Forecast",
        favicon=favicon_svg(),
        reload=False,
        show=_should_open_browser(),
    )


if __name__ == "__main__":
    main()
