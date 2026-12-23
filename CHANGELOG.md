# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

See [docs/VERSIONING.md](docs/VERSIONING.md) for how releases are cut and how a
version is retired.

## [Unreleased]

### Added

- The forecast chart has an "In today's money" switch next to the log scale. It divides every line and the amounts of the summary line by the price level of the average inflation rate, and the scenario total by that of the scenario inflation rate. The yearly table and the CSV export stay in the money of each year. The choice is saved.

## [0.12.0] - 2026-12-22

### Added

- The year in detail shows each one-time payment of the year (inheritance, bAV paid out at once, one-time payment of an Altersvorsorgedepot) with its amount before tax, its tax, the amount after tax and what it is used for: debt, ETF, Cash, living costs or not invested. `explain_forecast` returns these payments as a frame, too.
- The forecast calculates the income tax and the health, care and social insurance of every year from all pensions, payouts and jobs. The whole income of a year is taxed together with the tariff of 2026, so a bAV that is paid out at once costs more tax than a monthly one. Limits and brackets rise with the average inflation rate. Someone who retires before the state pension starts pays the contributions of a voluntary member. The rules, sources and simplifications are in `docs/specs/income-tax.md`.
- Profile inputs for the tax: single or married, the partner's yearly taxable income (with a scenario slider) and whether you have children (for the care insurance).
- The chart of the living costs has two lines, your net withdrawal and the total need with income tax, insurance and the tax on the ETF sale that pays for them. The ETF part is the full amount sold. The year in detail shows these charges and the income tax in % of the gross income. The yearly table and the CSV export have a column for the insurance.
- A Notgroschen has a buffer amount, and exactly this amount is protected: 0 keeps nothing, and 25,000 keeps 25,000. What the account holds above it is spent like other Cash. In retirement a shortfall is refilled from the ETFs at the last monthly contribution. The amount is fixed or grows at a yearly rate from today on.
- "Who pays for my living costs?": a chart with one bar per year of retirement shows how much comes from the state pension, VBLklassik, bAV, part-time income, inheritance, Altersvorsorgedepot, ETF, Cash and borrowed money. A switch shows it in today's money. A click on a bar or the select box shows the calculation of that year.
- A yearly check explains how the total changes from the start to the end of a year (contributions, growth, living costs, taxes and so on) and shows any difference.
- A pop-up warning when income has no ETF or Cash asset to go to. The CSV export then has the column `uninvested_income`.

### Changed

- "Year in detail" shows its tables below each other in one narrower column instead of side by side, with "Change of the total in this year" at the very bottom.
- The forecast chart, "Who pays for my living costs?", "Year in detail" and the yearly table each stand on their own card, like the inputs, on a slightly tinted panel. Thin lines separate the calculations of the year in detail.
- The year in detail names the tax on Cash interest "Already deducted from your Cash interest (tax)", so it no longer reads like a missing part of "Needed in total". The amounts stay the same.
- **Breaking:** interest on Cash is taxed, also that of a Notgroschen, before and in retirement. Interest and ETF gains share the saver's allowance of 1,000 EUR a year, and the tax of 26.375% on the rest is withheld from the interest. The interest also counts for the health insurance of voluntary members in the following year. The results of plans with much Cash or a high Cash rate get lower. Other plans can change slightly, because interest uses up a part of the allowance. The tax is in the taxes column, and the year in detail and the yearly check show it on its own line.
- **Breaking:** tax rates are calculated and no longer entered. The rates of VBLklassik and Altersvorsorgedepot are gone from the inputs, from saved states (they are dropped when a state loads) and from `config.json` (state pension 16%, VBL 16%, bAV). The results of every plan with a pension, a payout or a job change, and so do those of plans that retire before the state pension starts, because health insurance is due. For plans of ETF, Cash, purchases and inheritances, this changes only that insurance.
- **Breaking:** the monthly withdrawal is the net amount: what you have left after income tax, ETF tax, health and care insurance. The earliest retirement age and the highest withdrawal use the same rule. For the example scenario the age stays 65 and the highest withdrawal changes from 3,510 to 3,550 EUR.
- **Breaking:** part-time income is entered before taxes. Saved net amounts, also those of the scenario, are converted once to the gross income that leaves this amount if it is the only income of a single person. 1,500 EUR net become 2,024.12 EUR gross.
- **Breaking:** the tax refund of an Altersvorsorgedepot follows from your income instead of an entered rate, so it is now counted by default.
- **Breaking:** in Python, `Asset` loses `vbl_tax_rate`, `avd_marginal_tax_rate`, `avd_payout_tax_rate` and `avd_lump_sum_tax_rate`, and `job_monthly_income` is now `job_gross_monthly_income`. `UserProfile` gets `filing_status`, `partner_income`, `childless` and `start_year`. `StatePension` gets `annual_income`. In the forecast frame, `net_cashflow` holds income before tax, `taxes` includes the income tax, and the column `social_insurance` appears if contributions are due.
- **Breaking:** a bAV is now paid out either monthly until an end age (85 by default) or all at once at the bAV retirement age. This replaces "Transfer to ETF/Cash" and "Monthly gains income", so the results of every plan with a bAV change. The whole payout is taxed as income, not only the gains. The bAV is locked: living costs, purchases and debt no longer use its capital, so a plan that retires before the bAV age may have to borrow. Its contributions end when the payout starts. Saved states and profiles load with "All at once" for the old transfer and "Monthly until 85" for the old income. The ETF share is gone: what the living costs leave over repays debt and goes to the ETF, or to Cash without an ETF. In Python, `BAVStrategy` has the members `MONTHLY` and `LUMP_SUM`, and `Asset` has `bav_payout_end_age` instead of `bav_transfer_etf_ratio`. This does not change plans without a bAV.
- **Breaking:** a Notgroschen no longer protects the whole account. Saved states and profiles without a buffer amount load with the current Cash balance as the amount, so contributions and interest above it become spendable. The example scenario protects 15,000 and now spends the interest above it, which changes its results slightly. The inflation switch now raises the buffer amount; it no longer tops up the whole balance from the other assets. In Python, an `Asset` with `notgroschen=True` protects nothing until `notgroschen_target` is set.
- **Breaking:** a one-time payment (inheritance, bAV paid out at once, one-time payment of an Altersvorsorgedepot) no longer pays the living costs of its month. What its tax leaves repays debt and is then invested in the ETFs, or in Cash without an ETF, before and in retirement. Without both it still pays that month. This changes the results of plans with such a payment slightly, and no others.
- **Breaking:** Cash pays before ETF. Living costs with tax and insurance, purchases, loan payments, the repayment of debt and depot contributions in retirement use up the available Cash first (a Notgroschen only above its buffer amount) and only then sell ETFs. Before, both paid by their balance. The refill of a Notgroschen still comes from the ETFs. The results of plans with both an ETF and available Cash change; this rule does not change plans with only one of them. While Cash pays, the yearly tax allowance for ETF gains can stay unused. The highest withdrawal of the example scenario stays 3,550 EUR. The chart of the living costs shows Cash below ETF. In Python, `AllocationStrategy.CASH_FIRST` replaces `PROPORTIONAL`.
- A payout at once bears the additional income tax that it causes, in the month it arrives. The tax of the year stays the same, but the monthly tax and the tax rate of the year are now those of the regular income. The yearly check shows the tax on one-time payments on its own line.
- Income that a retirement month does not need now repays debt and is then invested in the ETFs, or in Cash without an ETF.
- The yearly table shows net cashflow and taxes as sums over the year ("p.a."), not as the values of the birthday month. A one-time purchase no longer looks like a monthly payment.

### Fixed

- The income of a bAV was taxed but never reached the plan. The new payout pays for the living costs, and the rest is invested.
- The capital of a bAV was spent like Cash from its retirement age on, without any tax. Now only the taxed payout is used.
- A state or VBLklassik pension above the monthly withdrawal was lost. The surplus is now invested.
- A button in an asset row, such as "Include in forecast" or "Delete asset", no longer makes the inputs panel jump up to the profile.

## [0.11.0] - 2026-12-21

### Added

- Every numerical input has a scenario slider next to it, except the current age and the end age: ages, amounts, today's balances, counts, shares and rates. The slider picks the scenario value itself, such as a retirement age of 65 or a gain of 9%, and only offers valid values (a depot payout start only 65 to 70).
- Each tile with sliders has a "Reset scenario" button that removes the scenario values of that tile only.

### Changed

- **Breaking:** the relative rate sliders (`rate * (1 + slider)`) are replaced by scenario values. Saved states and profiles with a moved slider load with the same scenario rate. `UserProfile`, `Asset` and `StatePension` lose their `*_slider` fields; they and `WithdrawalPlan` get a `scenario` mapping of field name to value; `ui_state.forecast_inputs` builds the domain objects from the UI state.
- Inputs and their sliders stand in two columns, input left and slider right; on a phone the slider stands under its input.
- The German label of the part-time monthly income is "Monatseinkommen nach Steuern", so it fits next to its slider.
- Each asset tile has a brighter background than the Assets card around it, so it is easier to see which parameters belong to which asset.

## [0.10.1] - 2026-12-21

### Changed

- The button below a scenario slider that resets it is labelled "Reset" instead of "0".

## [0.10.0] - 2026-12-21

### Added

- A click on the "0" below a scenario slider resets that slider to 0.

### Changed

- The bubble on a scenario slider shows the scenario rate, such as 9.0%, instead of the
  slider value.

## [0.9.0] - 2026-12-21

### Changed

- **Breaking:** every lower and upper bound of a rate is replaced by one slider from
  -1 to +1: the annual gain of ETF, bAV, Cash and Altersvorsorgedepot rows, the pension
  adjustment and the inflation. The slider sets the rate of one scenario,
  `rate * (1 + slider)`, shown next to it (6% with 0.5 gives 9%). The lines, the table,
  the CSV and the CLI keep your entered rates. The shaded area of the total now lies
  between your total and the scenario total, and the tooltip and the summary name the
  scenario total.
- **When can I retire?** shows each answer for your rates and, faded, for the
  scenario with the difference, such as `50 / 53 (+3)`. It replaces the worst and the
  best case.

### Removed

- Saved lower and upper bounds. Saved states and profiles that have them still load,
  with every slider at 0; the bounds are dropped.

## [0.8.0] - 2026-12-21

### Added

- **When can I retire?** above the chart: the earliest retirement age, and the highest
  monthly withdrawal at your retirement age, at which you never borrow money for living
  costs. With bounds on the rates you also see the worst and the best case.
- New asset type **Part-time income**: a monthly income after taxes between a start and
  an end age. The amount is in today's money and rises with inflation. In retirement it
  covers living costs first, and the rest repays debt or is invested. Before retirement
  it is invested in full.
- A calculator for income tax, solidarity surcharge, social contributions and net or gross
  pay by the law of 2026 ([docs/specs/income-tax.md](docs/specs/income-tax.md)). The
  forecast does not use it yet, so no result changes.
- `mise run spec-check`, also part of `mise run check` and CI: every requirement in
  `docs/specs/` needs a test marked with its ID, or a place on the list in
  `docs/specs/untested.md`.

### Changed

- `mise run app` prints a single URL and opens it in the default browser, on WSL the
  Windows one. Set `WEALTH_APP_OPEN_BROWSER=0` to start without a browser. The app now
  listens on `127.0.0.1` only, so other devices on the network can no longer reach it.
- Split the design document into `docs/ARCHITECTURE.md` and one spec per area in
  `docs/specs/`, without changing any rule. Every requirement has a new stable ID;
  `docs/specs/README.md` maps the old numbers to the new ones. The template for
  specs is in `docs/templates/`. Rejected options are kept in a `Decisions`
  section of the spec, and there are no separate change specs. `CLAUDE.md` and
  `ARCHITECTURE.md` are shortened.
- Debt is now repaid automatically. Every month, after living costs, your ETF and
  regular Cash assets repay debt from earlier months as far as they can. Selling ETF
  shares for this is taxed as usual. A bAV, a Notgroschen and an Altersvorsorgedepot are
  never used, and investment loans keep their own repayment plan. **Existing forecasts
  with debt show other numbers.** Forecasts that never have debt stay the same.

### Fixed

- `config.json` values that are not finite (`NaN` or `Infinity`) are rejected. Before, the
  app loaded some of them without an error.
- `mise run app` moves on to the next free port when its first one is in use. It used to
  stop with "address already in use".
- Keeping the Notgroschen at its inflation-adjusted level no longer causes debt when
  the other assets cover the top-up before tax but not after it. The top-up is now
  skipped in such a month.

## [0.7.0] - 2026-12-20

### Added

- New asset type **Altersvorsorgedepot**: the state-subsidised pension depot
  available in Germany from 2027. It has its own balance, contribution and gain
  rate, stays locked until the payout starts, and respects the legal maximum of
  6,840 EUR a year.
- State subsidy for it: basic allowance (up to 540 EUR a year), child allowance
  (up to 300 EUR per child and year), the one-time 200 EUR bonus for savers under
  25, and, if you enter your marginal tax rate, the additional tax refund. The
  yearly table shows it as its own "State subsidy p.a." column, so the monthly net
  cashflow stays monthly.
- Two payout options for it: monthly payout only, or a one-time payment of up to
  30% plus a smaller monthly payout. Both are taxed, cover your monthly withdrawal
  first, and pass any surplus on to your other assets.
- Optional lower and upper bounds on the annual gain of ETF, bAV, Cash and
  Altersvorsorgedepot assets, on the pension adjustment and on the average
  inflation rate. The chart then shades the range of the total between the worst
  and the best case within these bounds. The range is not a probability. Its
  values appear in the tooltip and, for the end age, above the chart.
- New switch "Keep paying in after early retirement" for the
  Altersvorsorgedepot (off by default). Contributions then continue until the
  payout starts and come out of your ETF and Cash, after living costs and never by
  borrowing. The forecast assumes that the state subsidy continues.
- The one-time payment option now says where the money goes: after tax it repays
  debt first, and the rest is invested in your ETF in the same month.
- A section rail on the left jumps to Profile, State pension, Assets, the
  forecast chart and the yearly table, and marks the section in view. On
  windows narrower than 1360px it opens from a menu button.
- Below 800px the inputs and the forecast stack in one column, so the app is
  usable on a phone.
- A short notice above the forecast chart says that the results are for
  information only, without guarantee and used at your own risk. The About
  window and the README hold a longer version.
- Icon-only buttons have accessible names, keyboard focus is visible, and a
  rail link moves it to its section.
- The package metadata declares the MIT license.

### Changed

- New page layout: a slim top bar with the logo, the title and the actions,
  and one panel with the inputs on the left and the chart and table on the
  right.
- Petrol is now the accent color of the whole app in light and dark mode,
  including switches, checkboxes and focused inputs, which were blue.
- The yearly table keeps its total column in view while the asset columns
  scroll sideways. A shadow marks columns hidden under it.
- Some inputs moved so that each rate has its bounds next to it: the monthly
  withdrawal now comes before the inflation rate, and the achieved state pension
  closes its panel.

### Fixed

- The chart's axis, gridline, legend and tooltip colors follow the color
  scheme. They were hard to read in dark mode.
- A line hidden through the chart legend stays hidden when an asset is added or
  removed.
- From the ninth line on, chart colors repeat with a dashed line, so no two
  series look the same.
- Loading a damaged settings profile shows an error and leaves your inputs as
  they were. Before, a value such as text in a number field replaced the assets,
  showed no message and stopped autosave, so later edits were lost.
- A damaged autosave file no longer keeps the app from opening. The app starts
  with the default values, says so, and keeps every damaged file, the first as
  `wealth_state.damaged.json`. If the file cannot be read or renamed, the app
  leaves it alone and turns autosave off for that page.
- Deleting all assets and reloading no longer keeps the app from opening, and
  profiles without assets can be loaded.
- Ages, amounts or rates too large for the forecast show an error message.
- Deleting or changing an asset while another input is invalid, for example two
  assets with the same name, shows the error message instead of only logging an
  internal error. The deleted asset no longer returns on reload.
- Clicking a button in an asset row, such as "Delete asset", right after typing a
  current value now works with the first click. Before, the click was lost.

## [0.6.2] - 2026-12-19

### Changed

- Upgraded all locked dependencies to their latest compatible versions
  (NiceGUI 4.2.0, fastapi 0.168.3, starlette 1.11.2, uvicorn 0.58.0,
  mypy 2.5.0, playwright 1.66.1, ruff 0.17.8, among others). Run
  `mise run install-browsers` after syncing to fetch the matching Chromium
  build.
- Number inputs set `precision` explicitly, because NiceGUI 4.2.0 no longer
  rounds the stored value to the display `format`. A value typed with extra
  decimals is still rounded when the field loses focus, so the forecast uses
  the number shown.

### Security

- NiceGUI 4.2.0 replaces `orjson`, which has unpatched vulnerabilities
  reachable through every socket message, with its patched fork `meteorjson`
  ([GHSA-v8r2-w4jh-4x2g](https://github.com/zauberzeug/nicegui/security/advisories/GHSA-v8r2-w4jh-4x2g)).
- NiceGUI 4.2.0 also removes the generated routes of source elements such as
  `ui.image` for file names that need URL encoding, which leaked one route per
  page load
  ([GHSA-78p7-qr38-4v6c](https://github.com/zauberzeug/nicegui/security/advisories/GHSA-78p7-qr38-4v6c)).

## [0.6.1] - 2026-12-11

### Changed

- Upgraded all locked dependencies to their latest compatible versions
  (NiceGUI 4.1.0, pandas 3.1.2, playwright 1.66.0, fastapi 0.167.0,
  ruff 0.17.7, among others). Run `mise run install-browsers` after syncing
  to fetch the matching Chromium build.

## [0.6.0] - 2026-10-28

### Changed

- Upgraded all locked dependencies to their latest compatible versions
  (NiceGUI 3.18.0, pandas 3.1.0, pytest 9.2.0, playwright 1.64.1,
  ruff 0.17.3, among others). Run `mise run install-browsers` after syncing
  to fetch the matching Chromium build.
- Moved to Python 3.15.2. `mise.toml`, `.python-version`, `requires-python`
  (now `>=3.15`), and the ruff and mypy targets all agree; previously
  `mise.toml` and the venv disagreed. Rebuild an existing venv with
  `rm -rf .venv && mise run sync`.

### Removed

- `SOFTWARE_ENGINEERING.md` and the links to it from `CLAUDE.md`,
  `README.md`, and the design doc.

## [0.5.2] - 2026-08-09

### Added

- "Average annual salary increase (%)" input in the State pension panel
  (0.1% steps, default 0.5%). Pension points are earned in proportion to each
  year's salary, so the accrued pension now compounds with the raise instead of
  crediting every working year the same amount. The engine and the read-only
  "Pension at age X" line share one formula
  (`pension.accrued_pension_growth`), so they can no longer disagree.

### Changed

- The default example now starts with 350 EUR/month of state pension already
  earned and a 40,000 EUR annual income (was 0 EUR and 50,000 EUR).

### Fixed

- The Notgroschen retirement top-up no longer counts as spending. It is drawn
  from the other assets on top of the monthly withdrawal (unchanged, and it can
  still trigger ETF capital-gains tax), but the money stays in the portfolio,
  so "Net Cashflow p.m." reported it as an outflow it never was: a 1,000 EUR
  withdrawal with a 24.77 EUR top-up read as -1,024.77 instead of -1,000.

## [0.5.1] - 2026-08-09

### Changed

- New default scenario in both the web app and the CLI: a 30-year-old (was 40)
  with a 100,000 EUR ETF savings plan at 500 EUR/month, a 15,000 EUR
  Notgroschen, a 100,000 EUR inheritance at age 70, and a 50,000 EUR car
  purchase at age 40. The old bAV and plain daily-account rows are gone from
  the defaults, so the starting example now shows one of every kind of entry.
  Saved profiles and any existing autosaved state are untouched.

### Fixed

- Chart and data table now sample the forecast on birthdays instead of every
  twelfth month from the forecast start. With a current age of, say, 25 years
  and 1 month, the row labelled "26" held the balance at 26 years and 1 month
  (12 monthly contributions), so changing the start month left every displayed
  value unchanged. It now shows the balance at exactly 26 years and 0 months
  (11 contributions). The forecast engine itself was already correct; only the
  yearly display sampling was off.

## [0.5.0] - 2026-08-09

### Added

- Cash assets can be marked as a **Notgroschen** (emergency fund): a protected
  buffer the forecast never withdraws from and never allocates into, so it
  survives even when the other assets are exhausted and the withdrawal turns
  into debt. Before retirement it takes contributions like any Cash account.
  A second tick box chooses what happens in retirement: leave the buffer alone,
  or keep its inflation adaption at a user-defined annual rate (0.1% steps),
  topped up monthly from the other assets and skipped in any month they cannot
  cover it. The buffer's role in a bear market (spending cash instead of
  selling ETFs) is deliberately not simulated; only its existence and upkeep
  are.

- New `Investment` asset type for planned purchases, in two modes. A *one-time
  purchase* (e.g. a car at age 55) is paid out of the assets in that month; a
  *financed purchase* (e.g. a house on a mortgage) takes on a loan at a given
  annual interest rate and repays it with a fixed monthly amount until it
  reaches zero. Purchases and repayments are raised from the assets exactly
  like a withdrawal (ETF capital-gains tax and borrowing included), and an
  outstanding loan reduces total wealth, so financing costs show up as the
  interest paid. Loan terms that never repay the loan (a payment at or below
  the first month's interest) are rejected with an explanatory error. What is
  bought is not tracked as wealth.

- Per-asset annual contribution adaption: every asset with a monthly
  contribution (ETF, bAV and Cash alike, so the daily account can now save a
  monthly amount too) gained an "Annual contribution change (%)" input in 0.1%
  steps, default 0%. The contribution steps up (or down, for a negative rate)
  on each anniversary of the forecast start, and is floored at zero so a
  pre-retirement contribution never turns into a withdrawal. Rates at or below
  -100% are rejected by the engine and clamped in the UI.

### Fixed

- Release script (`mise run release`) now strips ANSI color codes from the
  captured `uv version` output. Under `mise` (which forces color) the codes
  leaked into the git tag name, which git rejected, and into the changelog
  headers.

## [0.4.2] - 2026-06-28

### Fixed

- Clicking a spinner arrow (increment/decrement button) on a number input now
  refreshes the chart and data table immediately, without requiring an extra
  Enter keypress or tab away.

## [0.4.1] - 2026-06-18

### Added

- End-to-end tests (`tests/finev/test_e2e.py`, `mise run test-e2e`) that launch
  the two runnable entry points as real subprocesses — `python -m finev.cli`
  (mirroring `mise run run`) and `python -m finev.app` (mirroring `mise run app`)
  — asserting the CLI prints the forecast and the app server boots and serves the
  page.

### Fixed

- Editing a text or number input no longer "throws" the cursor out of the field.
  The live per-keystroke auto-refresh re-rendered the inputs while typing, which
  destroyed and recreated the widget being edited and stole focus. Text/number
  inputs now commit on **Enter or blur** (leaving the field); non-text controls
  (dropdowns, checkboxes, add/remove/reset) still update instantly. The old
  ~0.5s keystroke debounce is removed, since commits are now discrete events.

## [0.4.0] - 2026-06-13

### Added

- New **"Rentenanpassung p.a."** (annual pension adjustment) input in the State
  pension panel, defaulting to 1%. The state pension now grows at this rate over
  time independently of price inflation, instead of automatically tracking the
  inflation rate. When the adjustment rate is below inflation (e.g. 1% vs. 2%),
  the pension grows slower than the inflation-indexed withdrawal target, so its
  real value erodes — the realistic outcome for the German statutory pension.

### Changed

- Redesigned the app favicon/logo from the abstract growth-chart arrow to a
  detailed rocket on a starfield (the "escape velocity" motif).
- The state pension is no longer indexed to the inflation rate. Existing
  scenarios with inflation above 1% will show a lower real state pension than
  before, reflecting the new 1% default adjustment rate.

## [0.3.0] - 2026-06-13

### Added

- A single `?` help icon in each input panel header (Profile, State pension,
  Assets). Hovering it shows a concise read-me for that panel's parameters, in
  both English and German, after a 1.5 s deliberate-pause delay. The help box
  wraps at 40 character widths and uses a slightly larger (16px) font for
  readability. This replaces the per-field hover tooltips (which also fixed a
  duplicate-tooltip bug on some number inputs).

### Changed

- Default ETF annual gain rate raised from 5.0% to 6.0%. Only new ETF rows pick
  up the new default; saved profiles keep their stored rate.

### Removed

- The "e.g. wife" placeholder on the Profile name field (File window); the field
  is now empty until typed.

## [0.2.0] - 2026-06-13

### Added

- Chart toggle to switch the capital (y) axis between linear and logarithmic
  scale. The choice is persisted across reloads alongside the other UI
  preferences. In log view the axis bottom stays at 1000 €, while series values
  are clamped to a 1 € minimum so the log axis stays well-defined for
  non-positive values — a falling series descends past 1000 € and slides off the
  bottom of the chart on its own.

## [0.1.4] - 2026-06-12

### Fixed

- State (DRV) and VBLklassik pensions drawn while still working (start age before
  retirement age) are no longer dropped: in those gap months the combined net
  pension is invested in the highest-gain-rate ETF (or the highest-rate Cash asset
  when no ETF exists). From retirement onward they still offset the withdrawal
  target, so they are never counted twice.
- Working-year pension growth now accrues progressively (capped at retirement)
  instead of crediting the full to-retirement amount up front. A pension that
  starts before retirement no longer overstates its value during the gap years.

## [0.1.3] - 2026-06-09

### Changed

- Trim the README quickstart: drop the standalone "Run a console forecast"
  (`mise run run`) snippet, leaving the NiceGUI app as the primary entry point.

## [0.1.2] - 2026-06-09

### Added

- UI configuration file (`src/finev/ui_config.json`) and loader
  (`finev.ui_config`) for presentation-only settings: `MAX_WIDTH_PX` caps and
  centres the page content width (`0` = full width), and `COLOR_SCHEME`
  (`auto` | `light` | `dark`) selects the default color scheme. `auto` follows
  the operating system / browser `prefers-color-scheme` preference via
  `ui.dark_mode`.
- Navbar color-scheme toggle that cycles `auto → light → dark` live and persists
  the choice to the cached state (alongside the language).
- Theme CSS (`ui_view.theme_css`) so the navbar background, page/card surfaces
  and scrollbars follow the active scheme (keyed on Quasar's `body--dark`
  class), with a neutral-gray dark palette replacing Quasar's near-black
  defaults: a darker page behind clearly lighter mid-gray cards and data table.

## [0.1.1] - 2026-06-06

### Changed

- Sync `CLAUDE.md` with the current codebase: document the `i18n`,
  `profile_store`, and `greet` modules in the architecture table, and add the
  `coverage-ci`, `setup-repo`, and `branch-clean-up` mise tasks to the task table.
- Ignore Claude Code local settings and runtime state (`.claude/settings.local.json`,
  `.claude/scheduled_tasks.lock`).

## [0.1.0] - 2026-06-06

### Added

- Initial baseline release of the German personal-finance forecasting tool: a
  NiceGUI web app and CLI that projects wealth over time, accounting for ETF
  gains, bAV (occupational pension) transfers/payouts, DRV state pension,
  inheritance (Erbschaftsteuer), and German-specific taxation (Abgeltungssteuer
  and Soli).

[Unreleased]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.12.0...HEAD
[0.12.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.10.1...v0.11.0
[0.10.1]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.6.2...v0.7.0
[0.6.2]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.5.2...v0.6.0
[0.5.2]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.4.2...v0.5.0
[0.4.2]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.1.4...v0.2.0
[0.1.4]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/simonsteinberg/fin-escape-velocity/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/simonsteinberg/fin-escape-velocity/releases/tag/v0.1.0
