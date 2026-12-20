# One URL for the app, opened in the browser

## Why

`mise run app` printed one URL per network adapter, three on WSL, and the user had to
pick one and open it by hand. On a port in use it stopped instead of trying the next.

## Requirements added, changed or removed

- Added: UI-07 (one local URL, opened in the browser), UI-08 (next free port)
- Changed: none
- Removed: none

## Decisions and rejected alternatives

- Listen on `127.0.0.1` instead of `0.0.0.0`. The trade-off: a phone or another computer
  on the network can no longer open the app. A host option was rejected because nothing
  needs it.
- Open the browser through NiceGUI's `show`, which uses Python's `webbrowser`. On Ubuntu
  under WSL this reaches the Windows browser through `xdg-open` and `wslview`, so there
  is no WSL-specific code. The trade-off: it relies on that desktop setup.
- Look for a free port before the server starts. Retrying afterwards does not work,
  because uvicorn exits the process on a port in use. The trade-off: another process
  could take the port in the short time between the check and the start.

## Open questions

None.

## Tasks

- [x] Write the failing tests
- [x] Choose the port, the address and the browser option in `app.py`
- [x] Update the area spec and the other docs
