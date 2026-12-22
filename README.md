# Fin-Escape-Velocity

[![CI](https://github.com/simonsteinberg/fin-escape-velocity/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/simonsteinberg/fin-escape-velocity/actions/workflows/ci.yml)
[![Coverage](https://codecov.io/gh/simonsteinberg/fin-escape-velocity/branch/main/graph/badge.svg)](https://codecov.io/gh/simonsteinberg/fin-escape-velocity)

Wealth forecasting CLI and NiceGUI app, managed with mise and uv.

## Quickstart

Install tools and dependencies:
```bash
mise install
mise run sync
```
Launch the NiceGUI app:
```bash
mise run app
```
It prints one URL, http://127.0.0.1:8081 or the next free port, and opens it in
your default browser (on WSL, the Windows one). The app is reachable only from this
computer, not from other devices on your network. On WSL 2, Windows reaches it through
localhost forwarding, which is on by default: if the page does not load, check that
`.wslconfig` does not set `localhostForwarding=false`. To override the starting port:
```bash
WEALTH_APP_PORT=8090 mise run app
```
To start it without opening a browser:
```bash
WEALTH_APP_OPEN_BROWSER=0 mise run app
```
The task runs `python -m finev.app` through uv, so it does not depend on a pre-installed `finev-app` launcher.

## Defaults

The console forecast and UI start with the same example scenario, a 30-year-old
saving into an ETF:
- Current age 30, retirement age 67, end age 100
- ETF MSCI World, 100,000 EUR, 500 EUR/month
- Notgroschen (cash buffer), 15,000 EUR, with the same buffer amount
- Inheritance of 100,000 EUR at age 70
- One-time purchase (car) of 50,000 EUR at age 40
- State pension: 350 EUR/month already earned, 40,000 EUR annual income,
  0.5% average annual salary increase
- Monthly withdrawal after retirement: 3000 EUR

Withdrawals use Cash first (a Notgroschen only above its buffer amount), then ETFs.
ETF withdrawals apply taxes at 26.375% on 70% of the gains portion. The
console output includes yearly taxes, social insurance and net cashflow.

You enter no tax rates. The app calculates the income tax and the health and care insurance
of every year from your pensions, payouts and jobs, for a single person or a couple. The
monthly withdrawal is what you have left after them. The law of 2026 is used, and its limits
rise with inflation. The rules and what they leave out are in
[docs/specs/income-tax.md](docs/specs/income-tax.md).

In the app you can also add a state-subsidised pension depot
(Altersvorsorgedepot, from 2027). The rules and their sources are in
[docs/sources/altersvorsorgedepot.md](docs/sources/altersvorsorgedepot.md).

You can also add part-time income with a start age, an end age and a monthly
amount before taxes. It rises with inflation and covers living costs first.

Each numerical input (except the current age and the end age) has a slider next
to it that picks a scenario value, such as a gain of 9% instead of 6% or a
retirement age of 65. The thumb bubble shows that value, the "Reset" button below
the slider removes it, and "Reset scenario" removes all scenario values of one
tile. The chart then shades the area between the total with your inputs and the
total of the scenario.

Above the chart, "When can I retire?" shows the earliest retirement age and the
highest monthly withdrawal at which you never borrow money for living costs. The
rule is in [docs/specs/retirement-finder.md](docs/specs/retirement-finder.md).

Below the chart, "Who pays for my living costs?" shows for each year of retirement how
much comes from the state pension, other income, bAV, Cash, ETF or borrowed money. Choose
a year to see its calculation, and a check that explains how the total changed in that
year. The rules are in [docs/specs/cashflow.md](docs/specs/cashflow.md).

To customize the console defaults, edit `src/finev/cli.py`.

## Disclaimer

This tool is a private planning aid. The forecasts rest on your inputs and on
simplified assumptions about returns, inflation, taxes and pensions, and actual
results will differ. There is no guarantee that the calculations are correct,
complete, up to date or suitable for your purpose. They are not financial, tax
or legal advice. You use the tool and its results at your own risk.

## Project Setup and Customization

### Rename the project

Use the `setup-repo` task to rename the entire project from `finev` to your desired project name:

```bash
mise run setup-repo -- myproject
```

This task will:
- Rename the `src/finev/` directory to `src/myproject/`
- Replace all occurrences of `finev` with `myproject` across the repository (in Python files, configuration files, documentation, etc.)
- Exclude git, cache, and build directories from the search

**Example:**
```bash
mise run setup-repo -- workflow_engine
```

**Requirements for the project name:**
- Must start with a letter or underscore
- Can only contain alphanumeric characters and underscores (no hyphens or special characters)

## Mise commands

| Command | Purpose |
| --- | --- |
| `mise install` | Install toolchain versions defined in `mise.toml`. |
| `mise run sync` | Install project dependencies with uv. |
| `mise run run` | Run the console forecast and print yearly totals. |
| `mise run app` | Launch the NiceGUI app on the first available port (default 8081) and open it in the browser. |
| `mise run format` | Format code with Ruff. |
| `mise run format-check` | Check formatting without writing changes. |
| `mise run lint` | Run Ruff lint checks. |
| `mise run typecheck` | Run mypy static type checks. |
| `mise run spec-check` | Check that every requirement in `docs/specs/` has a test or is listed as untested. |
| `mise run check` | Run format-check, lint, typecheck, spec-check, and tests together. |
| `mise run test` | Run the test suite. |
| `mise run coverage` | Run tests with terminal coverage summary. |
| `mise run coverage-ci` | Run tests and write CI coverage artifacts to `reports/`. |
| `mise run setup-repo -- <name>` | Rename the project to a new module name. |

## Code layout
- `cli.py`: Console entrypoint and default scenario.
- `forecast.py`: Forecast engine and validation logic.
- `cashflow.py`: Who pays for the living costs, and the yearly check of the total.
- `pension.py`: Pure DRV state-pension estimate helpers (display-only).
- `models.py`: Domain models and defaults.
- `config.py`: Loads and validates `config.json` tax parameters.
- `ui_state.py`: Pure UI state — defaults, persistence, coercion, row→Asset.
- `ui_view.py`: Pure UI presentation helpers (formatting, chart, display frame).
- `ui_cashflow.py`: Pure presentation helpers for the living costs and the check.
- `ui.py`: NiceGUI page composition.
- `app.py`: NiceGUI server entrypoint.

Engineering conventions are documented in
[CLAUDE.md](CLAUDE.md); the rules and requirements of
each area are in [docs/specs/](docs/specs/README.md), and the engine's step order is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quality checks

- Pre-commit runs format-check, lint, typecheck, spec-check, and tests before each commit.
- CI runs the same gates on pull requests and on pushes to `main`.
- Coverage percentage badge is published via Codecov (requires repository secret `CODECOV_TOKEN`).
