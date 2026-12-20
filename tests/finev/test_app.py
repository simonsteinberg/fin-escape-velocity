import errno
import socket
from typing import Any

import pytest

from finev import app


def test_candidate_ports_increments() -> None:
    assert app._candidate_ports(8081, 3) == [8081, 8082, 8083]


def test_main_rejects_non_integer_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WEALTH_APP_PORT", "abc")
    monkeypatch.setattr(app, "register_routes", lambda: None)

    with pytest.raises(ValueError, match="WEALTH_APP_PORT must be an integer"):
        app.main()


def test_main_rejects_non_positive_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WEALTH_APP_PORT", "0")
    monkeypatch.setattr(app, "register_routes", lambda: None)

    with pytest.raises(
        ValueError, match="WEALTH_APP_PORT must be a positive integer"
    ):
        app.main()


def _listen(host: str) -> socket.socket:
    """Return a socket listening on a free port of the given address."""
    return socket.create_server((host, 0))


@pytest.mark.spec("UI-08")
@pytest.mark.parametrize("host", ["127.0.0.1", "0.0.0.0"])
def test_first_free_port_skips_a_port_in_use(host: str) -> None:
    with _listen(host) as busy, _listen("127.0.0.1") as other:
        busy_port = busy.getsockname()[1]
        free_port = other.getsockname()[1]
        other.close()

        assert app._first_free_port([busy_port, free_port]) == free_port


def test_first_free_port_reuses_a_port_in_time_wait() -> None:
    """A quick restart keeps its port although old connections linger."""
    with _listen("127.0.0.1") as server:
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port)) as client:
            connection, _ = server.accept()
            # The side that closes first is the one left in TIME_WAIT.
            connection.close()
            assert client.recv(1) == b""

    with socket.socket() as plain, pytest.raises(OSError):
        plain.bind(("127.0.0.1", port))
    assert app._first_free_port([port]) == port


@pytest.mark.spec("UI-08")
def test_first_free_port_raises_when_all_are_in_use() -> None:
    with _listen("127.0.0.1") as first, _listen("127.0.0.1") as second:
        ports = [first.getsockname()[1], second.getsockname()[1]]

        with pytest.raises(
            RuntimeError,
            match=f"starting at {ports[0]} after 2 attempts",
        ):
            app._first_free_port(ports)


def test_first_free_port_does_not_hide_other_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny(self: socket.socket, address: object) -> None:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(app.socket.socket, "bind", deny)

    with pytest.raises(PermissionError):
        app._first_free_port([80, 81])


def _run_main(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Run ``main`` without a server and return the ``ui.run`` arguments."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(app, "register_routes", lambda: None)
    monkeypatch.setattr(app.ui, "run", lambda **kwargs: calls.append(kwargs))
    app.main()
    (call,) = calls
    return call


@pytest.mark.spec("UI-07", "UI-08")
def test_main_serves_on_loopback_at_the_next_free_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _listen("127.0.0.1") as busy:
        busy_port = busy.getsockname()[1]
        monkeypatch.setenv("WEALTH_APP_PORT", str(busy_port))

        call = _run_main(monkeypatch)

    assert call["host"] == "127.0.0.1"
    assert busy_port < call["port"] < busy_port + 50


@pytest.mark.spec("UI-07")
@pytest.mark.parametrize(
    ("value", "expected"), [(None, True), ("1", True), ("0", False)]
)
def test_main_opens_the_browser_unless_opted_out(
    monkeypatch: pytest.MonkeyPatch, value: str | None, expected: bool
) -> None:
    if value is None:
        monkeypatch.delenv("WEALTH_APP_OPEN_BROWSER", raising=False)
    else:
        monkeypatch.setenv("WEALTH_APP_OPEN_BROWSER", value)

    assert _run_main(monkeypatch)["show"] is expected


def test_main_rejects_an_unknown_open_browser_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WEALTH_APP_OPEN_BROWSER", "no")

    with pytest.raises(
        ValueError, match="WEALTH_APP_OPEN_BROWSER must be 0 or 1"
    ):
        _run_main(monkeypatch)
