# Wealth Forecast App: Architecture

> **Status:** living document describing the *current* implementation of `finev`,
> reflecting what the code actually does today. The operational
> checklist is in [CLAUDE.md](../CLAUDE.md).
>
> The rules and requirements of each area are in [specs/](specs/README.md).

## Overview

Fin-Escape-Velocity (`finev`) is a German personal-finance forecasting tool. It
projects the monthly value of a user's assets from their current age through an
end age (default 100), accounting for:

- asset-specific compound growth,
- pre-retirement monthly contributions,
- post-retirement monthly withdrawals (net-target, grossed up for tax),
- German **Abgeltungssteuer** (capital-gains tax) + **Soli** on ETF gains, with
  the annual tax-free allowance (*Sparerpauschbetrag*) and partial exemption
  (*Teilfreistellung*),
- occupational pension (**bAV**) transfer/payout strategies,
- statutory state pension (**DRV**) income that offsets withdrawals,
- **VBLklassik** public-sector occupational pension as a lifelong, income-taxed
  annuity that offsets withdrawals,
- **part-time income** during a chosen period, before or in retirement,
- the state-subsidised **Altersvorsorgedepot** (from 2027) with allowances, tax
  refund and two payout options,
- inheritance events with **Erbschaftsteuer** by heir class,
- an optional worst to best case range of the total, from user-defined bounds on
  the rates,
- the earliest retirement age and the highest withdrawal without borrowing for living
  costs ([retirement-finder.md](specs/retirement-finder.md)).

It ships as both a NiceGUI web app and a CLI, backed by a single pure forecasting
engine.

## Goals and non-goals

### Goals

- Produce a **deterministic, monthly** forecast per asset and for the total
  portfolio, from current age through end age inclusive.
- Show how far the total moves when the gain rates, the pension adjustment and inflation
  stay within bounds the user chooses ([uncertainty.md](specs/uncertainty.md#rules)).
- Keep all domain math in a pure engine that is unit-testable without a UI.
- Drive every German tax constant from configuration, not code, so rule changes
  are data edits.
- Remain easy to extend: new asset types, per-month adjustments, and alternative
  tax regimes should slot in without rewriting the monthly loop.

### Non-goals (current iteration)

- No Monte-Carlo / stochastic modelling: growth rates are deterministic. The range of
  the total ([uncertainty.md](specs/uncertainty.md#rules)) is a worst and a best case
  from three deterministic runs, so it makes no statement about probability.
- No FX conversion — the currency field is a display label only.
- No multi-user *accounts* (authentication / per-user server sessions). Multiple
  people are supported instead through named **settings profiles** persisted via
  a pluggable store (local disk today; an S3/database backend can be added by
  implementing the same interface).
- No real-time market data; all inputs are user-supplied or configured.

Limits of a single area are in the "Out of scope" section of its
[area spec](specs/README.md).

## Definitions

| Term | Meaning |
|---|---|
| **Current age** | Age at forecast start, in whole years plus optional months (0–11). |
| **Retirement age** | Age at which contributions stop and withdrawals begin (default 67). |
| **End age** | Last age included in the forecast (default 100). |
| **Monthly step** | Forecast granularity: one calculation per month. |
| **Cost basis** | Sum of contributions/capital paid into an asset; grows with contributions, shrinks proportionally on withdrawal, never written down by market loss. |
| **Gains** | `balance − cost_basis`; the taxable component of a withdrawal. |
| **Gross withdrawal** | Amount removed from the portfolio before tax. |
| **Net cashflow** | What the user actually receives/contributes after taxes in a month. |
| **bAV** | *Betriebliche Altersvorsorge* — occupational pension. |
| **bAV strategy** | How a bAV pays out: `transfer` (move balance to ETF/Cash over a window) or `income` (pay monthly gains). |
| **DRV** | *Deutsche Rentenversicherung* — the statutory state-pension system. |
| **VBLklassik** | Mandatory public-sector occupational pension (*Zusatzversorgung*) run by the VBL: a defined-benefit lifelong annuity of €4/Versorgungspunkt gross monthly, fully income-taxed and (here) not inflation-compensated. |
| **Altersvorsorgedepot** | State-subsidised private pension depot without a capital guarantee, available from 2027 (§ 1 Abs. 1b AltZertG). |
| **Zulagen** | Allowances the state pays into the depot: *Grundzulage*, *Kinderzulage* and a one-time bonus for savers under 25. |
| **Günstigerprüfung** | Tax-office check that refunds the part of the § 10a tax saving that exceeds the allowances. |
| **Erbschaftsteuer** | German inheritance tax, by heir class and Freibetrag. |
| **Bound** | Optional lower or upper limit the user sets around a rate. |
| **Range of the total** | Worst to best case of the total when every bounded rate sits at its unfavourable or favourable end ([uncertainty.md](specs/uncertainty.md#rules)). |
| **Teilfreistellung** | Partial tax exemption on equity-fund gains (30%). |
| **Sparerpauschbetrag** | Annual capital-gains tax-free allowance (€1,000). |

## Modules

The domain flows in one direction:

```
models → config / altersvorsorge / social_insurance / income_tax / net_pay / forecast / uncertainty / retirement / pension → ui_state / ui_view → ui / cli / app
```

Business logic stays in the pure engine modules. The presentation modules
(`ui.py`, `cli.py`, `app.py`) only call the engine and render results — they
contain no domain math.

| Module | Role | Pure? |
|---|---|---|
| [`models.py`](../src/finev/models.py) | Domain types (`UserProfile`, `Asset`, `StatePension`, `WithdrawalPlan`) and enums (`AssetType`, `BAVStrategy`, `AllocationStrategy`, `InheritanceRelationship`, `FilingStatus`); default gain rates. | ✅ |
| [`config.py`](../src/finev/config.py) | Loads and validates `config.json` into frozen typed dataclasses; exposes ETF/DRV/Erbschaftsteuer/income tax/social insurance parameters and derived rates. | ✅ |
| [`forecast.py`](../src/finev/forecast.py) | The calculation engine: validates inputs, builds an immutable per-run context, runs the monthly pipeline, returns a pandas `DataFrame`. | ✅ |
| [`uncertainty.py`](../src/finev/uncertainty.py) | Worst and best case of the total: builds the scenarios from the rate bounds, runs the engine and returns the lower and upper total per month. | ✅ |
| [`retirement.py`](../src/finev/retirement.py) | Search for the earliest retirement age and the highest withdrawal without borrowing for living costs. Picks the plans to try, the engine decides. | ✅ |
| [`pension.py`](../src/finev/pension.py) | DRV state-pension **display** estimates (growth-per-working-year, early-retirement penalty, pension at start). No I/O. | ✅ |
| [`altersvorsorge.py`](../src/finev/altersvorsorge.py) | Altersvorsorgedepot rules: allowances, tax refund, contribution maximum, payout instalment and the taxable part of a payout. No I/O, no timeline. | ✅ |
| [`income_tax.py`](../src/finev/income_tax.py) | Income tax tariff, solidarity surcharge, tax saving of a deduction and taxable income. Not used by the forecast yet. No I/O, no timeline. | ✅ |
| [`social_insurance.py`](../src/finev/social_insurance.py) | Social contributions of employees (with mini-job and transition range) and pensioners. Not used by the forecast yet. No I/O, no timeline. | ✅ |
| [`net_pay.py`](../src/finev/net_pay.py) | Net pay of a job from its gross pay and the inverse. Not used by the forecast yet. No I/O, no timeline. | ✅ |
| [`i18n.py`](../src/finev/i18n.py) | UI internationalization: the English/German translation catalog and lookup helpers (`translate`, `normalize_language`, `make_translator`), with English→key fallback. No NiceGUI dependency. | ✅ |
| [`ui_state.py`](../src/finev/ui_state.py) | UI defaults, JSON state persistence (autosave cache, incl. the language preference), value coercion/clamping, row normalization, row→`Asset` conversion. No NiceGUI dependency. | ✅ |
| [`profile_store.py`](../src/finev/profile_store.py) | Named settings-profile storage behind the `ProfileStore` abstraction; `LocalDiskProfileStore` keeps one JSON file per profile. Pluggable backend (S3/DB later). No NiceGUI dependency. | ✅ |
| [`ui_view.py`](../src/finev/ui_view.py) | Presentation helpers: currency formatting, chart/table option shaping, yearly display frame, version label text, and loaders for the bundled `static/` files (favicon, `theme.css`, `frame.js`). No NiceGUI dependency. | ✅ |
| [`ui_config.py`](../src/finev/ui_config.py) | Loads and validates `ui_config.json` (layout max width, color scheme) into a frozen typed dataclass; maps the scheme to NiceGUI's dark-mode value and the width to a CSS declaration, and provides the navbar toggle's cycle/icon helpers. No NiceGUI dependency. | ✅ |
| [`ui.py`](../src/finev/ui.py) | NiceGUI page. The `_WealthPage` controller holds widget refs + state and binds event handlers as methods; `build_wealth_page()` is the thin entry point. | ❌ (presentation) |
| [`app.py`](../src/finev/app.py) | NiceGUI server launcher on `127.0.0.1`; auto-selects a free port in 8081–8130 and opens the browser; honours `WEALTH_APP_PORT` and `WEALTH_APP_OPEN_BROWSER`. | ❌ (I/O) |
| [`cli.py`](../src/finev/cli.py) | Console entry point: builds a default scenario, prints a yearly summary table. | ❌ (I/O) |

`config.json` is the authoritative source for all German tax constants. When a
tax rule changes, edit the JSON — not the Python. `ui_config.json` is the
authoritative source for the presentation-only UI settings (layout max width and
color scheme); see [web app](specs/web-ui.md#web-app-nicegui).

## Engine internals

`forecast_wealth()` is structured as an ordered pipeline of small pure step
functions over a shared mutable `_MonthlyState`, parameterised by an immutable
`_EngineParams`:

1. `_apply_inheritance` — credit net inheritance proceeds due this month.
2. `_apply_contributions` and `_apply_pre_retirement_income` (pensions and part-time
   income) *(pre-retirement)*, then `_settle_depot_year` and
   `_apply_depot_payout` for an Altersvorsorgedepot (both phases), then
   `_apply_withdrawal` *(post-retirement)*, which first uses the pensions, part-time
   income and the depot payout. An Altersvorsorgedepot contribution after
   retirement and its year settlement run after step 5 instead
   ([altersvorsorgedepot.md](specs/altersvorsorgedepot.md#rules)).
3. `_repay_debt` (both phases): repay debt from earlier months out of ETF and Cash
   ([debt.md](specs/debt.md#rules)).
4. `_apply_notgroschen_topup` *(post-retirement)* — keep a protected Cash buffer level.
5. `_apply_investments` — pay for a purchase due this month and service any
   financed-investment loan.
6. `_apply_bav_transfer` — move an in-window slice of each TRANSFER bAV to ETF/Cash.
7. `_apply_bav_income` — pay out monthly gains from INCOME bAV (freezes its principal).
8. `_apply_growth` — compound each balance by its monthly rate (skipping frozen assets).
9. `_apply_debt_interest`, then `_apply_insolvency_floor`: compound the remaining debt
   and cap it.

`_apply_withdrawal` and `_apply_investments` raise money through the same helper,
`_draw_from_assets` (gross-up → proportional allocation → tax → borrow the
shortfall), so a purchase costs exactly what a withdrawal of the same size costs.
`_apply_notgroschen_topup`, `_repay_debt` and the depot contribution after retirement
never borrow. They sell through the same `_sell_assets` and book the sale as an internal
transfer: the top-up only if the assets cover it in full after tax, the other two
through the shared `_move_out_of_etf_and_cash`.

This shape realises the design intent that new per-month adjustments and asset
types slot in as additional steps/handlers rather than edits to a monolithic loop.

## Configuration (`config.json`)

Validated on load into frozen dataclasses (`FinevConfig` → `DrvConfig`, `VblConfig`,
`AvdConfig`, `EtfTaxConfig`, `InheritanceTaxConfig`). Fractions are range-checked
`[0,1]`, euro amounts checked non-negative/positive as appropriate.

The values of each area are described in its spec.

## CLI

`mise run run` runs `cli.run()`: the same default scenario the web app starts with (see
[Default scenario](#default-scenario)), printed as a yearly summary table of per-asset
balances, total, taxes, and net cashflow. Only balance-holding assets get a column
(`cli.balance_asset_names`), so the inheritance and the planned purchase show up through
their effect on the totals rather than as columns of their own.

## Default scenario

With no cached state, both entry points start from the same example
(`ui_state.default_asset_rows` / `cli.build_default_assets`): a 30-year-old
retiring at 67 with the forecast running to 100, holding

| Row | Type | Values |
|---|---|---|
| ETF MSCI World | ETF | 100,000 €, 500 €/month, 6% p.a. |
| Notgroschen | Cash (Notgroschen) | 15,000 €, no contribution, 0.5% p.a. |
| (state pension) | — | 350 €/month already earned, 40,000 € annual income, 0.5% average salary increase |
| Inheritance | Inheritance | 100,000 € gross at age 70, Klasse I (child) |
| Car | Investment (one-time) | 50,000 € at age 40 |

plus a €3,000/month withdrawal from retirement. The scenario is chosen so a
first-time user sees a working example of every kind of entry — a savings plan,
a protected buffer, a windfall and a planned purchase — instead of an empty
form. The inheritance sits well inside the 400,000 € Klasse-I Freibetrag, so it
arrives tax-free until the user changes it.

## Extensibility and design constraints

- **Engine/UI separation:** presentation modules must contain no domain math;
  business logic stays in `forecast`/`config`/`pension`/`altersvorsorge`/`income_tax`/
  `social_insurance`/`net_pay`.
- **Per-month hook points:** new monthly adjustments are added as pipeline steps
  in `forecast_wealth`, not as edits to a monolithic loop.
- **Asset types:** adding a type means adding handling to the relevant step
  functions (and UI rows), not branching everywhere.
- **Pluggable tax rules:** ETF, DRV, and Erbschaftsteuer parameters are
  config-driven and replaceable; alternative regimes are a config/dataclass swap.
- **Typed models at the boundary:** inputs/outputs are explicit frozen dataclasses
  and enums; illegal states (e.g. unknown strategy/relationship) are rejected at
  validation time.

## Quality gates

Reproducible via `mise` tasks (the same gates CI runs): `format-check`, `lint`
(Ruff), `typecheck` (mypy, strict-ish), `spec-check`, `test` (pytest), and
`coverage` (minimum **58%**). `mise run check` runs all but the coverage together.
See [CLAUDE.md](../CLAUDE.md) for the pre-commit and PR workflow.

A test names the requirements of the [area specs](specs/README.md) that it checks with
`@pytest.mark.spec("TAX-01")`. `spec-check`
([`.tasks/spec_check.py`](../.tasks/spec_check.py)) reads these markers from the source
of the tests, without running them. It fails when a requirement has neither a test nor
a place on the list of [requirements without a test](specs/untested.md), and when a
marker or the list names an unknown ID. It cannot judge whether a test really checks
the requirement, and it counts a marker on a test that pytest skips or never collects,
such as one nested in a function. That is left to the review.

The tests of the app are in [`tests/finev/`](../tests/finev/). `test_e2e.py` adds end-to-end coverage of the two runnable entry points
— it launches `python -m finev.cli` (as `mise run run`) and `python -m finev.app` (as
`mise run app`) as real subprocesses and asserts the CLI prints the forecast and the app
server boots and serves the page (run on demand via `mise run test-e2e`).
`test_ui_browser.py` drives the running page in headless Chromium; it is skipped where the browser is not installed (`mise run install-browsers`), which
includes CI.

## Versioning and releases

The project follows **Semantic Versioning** (`MAJOR.MINOR.PATCH`). The canonical
version is the `version` field of `pyproject.toml`; it is read at runtime via
`finev.greet.get_version()` (package metadata) and surfaced in the web UI title
and the `finev-version` CLI. Releases are git tags `vX.Y.Z` with matching GitHub
Releases, cut by `mise run release` and published by
[`.github/workflows/release.yml`](../.github/workflows/release.yml) on tag push.
History is tracked in [`CHANGELOG.md`](../CHANGELOG.md) (Keep a Changelog). The
full scheme — including how a vulnerable version is retired via a GitHub Security
Advisory and a superseding release — is documented in
[docs/VERSIONING.md](VERSIONING.md).
