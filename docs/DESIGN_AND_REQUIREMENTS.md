# Wealth Forecast App — Design and Requirements

> **Status:** living document describing the *current* implementation of `finev`,
> reflecting what the code actually does today. The operational
> checklist is in [CLAUDE.md](../CLAUDE.md).

---

## 1. Overview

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
- the state-subsidised **Altersvorsorgedepot** (from 2027) with allowances, tax
  refund and two payout options,
- inheritance events with **Erbschaftsteuer** by heir class,
- an optional worst to best case range of the total, from user-defined bounds on
  the rates.

It ships as both a NiceGUI web app and a CLI, backed by a single pure forecasting
engine.

---

## 2. Goals and non-goals

### Goals

- Produce a **deterministic, monthly** forecast per asset and for the total
  portfolio, from current age through end age inclusive.
- Show how far the total moves when the gain rates, the pension adjustment and
  inflation stay within bounds the user chooses (§7.15).
- Keep all domain math in a pure engine that is unit-testable without a UI.
- Drive every German tax constant from configuration, not code, so rule changes
  are data edits.
- Remain easy to extend: new asset types, per-month adjustments, and alternative
  tax regimes should slot in without rewriting the monthly loop.

### Non-goals (current iteration)

- No Monte-Carlo / stochastic modelling: growth rates are deterministic. The range
  of the total (§7.15) is a worst and a best case from three deterministic runs, so
  it makes no statement about probability.
- No FX conversion — the currency field is a display label only.
- No multi-user *accounts* (authentication / per-user server sessions). Multiple
  people are supported instead through named **settings profiles** persisted via
  a pluggable store (local disk today; an S3/database backend can be added by
  implementing the same interface).
- No lifelong annuity (*Leibrente*) from an Altersvorsorgedepot: it needs an
  insurer's annuity factor. Only the payout plan (*Auszahlungsplan*) is modelled.
- No early withdrawal (housing, *schädliche Verwendung*) and no inheritance of an
  Altersvorsorgedepot.
- No real-time market data; all inputs are user-supplied or configured.

---

## 3. Definitions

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
| **Range of the total** | Worst to best case of the total when every bounded rate sits at its unfavourable or favourable end (§7.15). |
| **Teilfreistellung** | Partial tax exemption on equity-fund gains (30%). |
| **Sparerpauschbetrag** | Annual capital-gains tax-free allowance (€1,000). |

---

## 4. Architecture

The domain flows in one direction:

```
models → config / altersvorsorge / forecast / uncertainty / pension → ui_state / ui_view → ui / cli / app
```

Business logic stays in the pure engine modules. The presentation modules
(`ui.py`, `cli.py`, `app.py`) only call the engine and render results — they
contain no domain math.

| Module | Role | Pure? |
|---|---|---|
| [`models.py`](../src/finev/models.py) | Domain types (`UserProfile`, `Asset`, `StatePension`, `WithdrawalPlan`) and enums (`AssetType`, `BAVStrategy`, `AllocationStrategy`, `InheritanceRelationship`); default gain rates. | ✅ |
| [`config.py`](../src/finev/config.py) | Loads and validates `config.json` into frozen typed dataclasses; exposes ETF/DRV/Erbschaftsteuer parameters and derived rates. | ✅ |
| [`forecast.py`](../src/finev/forecast.py) | The calculation engine: validates inputs, builds an immutable per-run context, runs the monthly pipeline, returns a pandas `DataFrame`. | ✅ |
| [`uncertainty.py`](../src/finev/uncertainty.py) | Worst and best case of the total: builds the two scenarios from the rate bounds, runs the engine and returns the lower and upper total per month. | ✅ |
| [`pension.py`](../src/finev/pension.py) | DRV state-pension **display** estimates (growth-per-working-year, early-retirement penalty, pension at start). No I/O. | ✅ |
| [`altersvorsorge.py`](../src/finev/altersvorsorge.py) | Altersvorsorgedepot rules: allowances, tax refund, contribution maximum, payout instalment and the taxable part of a payout. No I/O, no timeline. | ✅ |
| [`i18n.py`](../src/finev/i18n.py) | UI internationalization: the English/German translation catalog and lookup helpers (`translate`, `normalize_language`, `make_translator`), with English→key fallback. No NiceGUI dependency. | ✅ |
| [`ui_state.py`](../src/finev/ui_state.py) | UI defaults, JSON state persistence (autosave cache, incl. the language preference), value coercion/clamping, row normalization, row→`Asset` conversion. No NiceGUI dependency. | ✅ |
| [`profile_store.py`](../src/finev/profile_store.py) | Named settings-profile storage behind the `ProfileStore` abstraction; `LocalDiskProfileStore` keeps one JSON file per profile. Pluggable backend (S3/DB later). No NiceGUI dependency. | ✅ |
| [`ui_view.py`](../src/finev/ui_view.py) | Presentation helpers: currency formatting, chart/table option shaping, yearly display frame, version label text, and loaders for the bundled `static/` files (favicon, `theme.css`, `frame.js`). No NiceGUI dependency. | ✅ |
| [`ui_config.py`](../src/finev/ui_config.py) | Loads and validates `ui_config.json` (layout max width, color scheme) into a frozen typed dataclass; maps the scheme to NiceGUI's dark-mode value and the width to a CSS declaration, and provides the navbar toggle's cycle/icon helpers. No NiceGUI dependency. | ✅ |
| [`ui.py`](../src/finev/ui.py) | NiceGUI page. The `_WealthPage` controller holds widget refs + state and binds event handlers as methods; `build_wealth_page()` is the thin entry point. | ❌ (presentation) |
| [`app.py`](../src/finev/app.py) | NiceGUI server launcher; auto-selects a free port in 8081–8130; honours `WEALTH_APP_PORT`. | ❌ (I/O) |
| [`cli.py`](../src/finev/cli.py) | Console entry point: builds a default scenario, prints a yearly summary table. | ❌ (I/O) |

`config.json` is the authoritative source for all German tax constants. When a
tax rule changes, edit the JSON — not the Python. `ui_config.json` is the
authoritative source for the presentation-only UI settings (layout max width and
color scheme); see [§9.1](#91-web-app-nicegui).

### Engine internals

`forecast_wealth()` is structured as an ordered pipeline of small pure step
functions over a shared mutable `_MonthlyState`, parameterised by an immutable
`_EngineParams`:

1. `_apply_inheritance` — credit net inheritance proceeds due this month.
2. `_apply_contributions` *(pre-retirement)*, then `_settle_depot_year` and
   `_apply_depot_payout` for an Altersvorsorgedepot (both phases), then
   `_apply_withdrawal` *(post-retirement)*.
   An Altersvorsorgedepot contribution after retirement and its year
   settlement run after step 4 instead (§7.14).
3. `_apply_notgroschen_topup` *(post-retirement)* — keep a protected Cash buffer level.
4. `_apply_investments` — pay for a purchase due this month and service any financed-investment loan.
5. `_apply_bav_transfer` — move an in-window slice of each TRANSFER bAV to ETF/Cash.
6. `_apply_bav_income` — pay out monthly gains from INCOME bAV (freezes its principal).
7. `_apply_growth` — compound each balance by its monthly rate (skipping frozen assets).

`_apply_withdrawal`, `_apply_investments` and `_apply_notgroschen_topup` all
raise money through the same helper, `_draw_from_assets` (gross-up →
proportional allocation → tax → borrow the shortfall), so a purchase costs
exactly what a withdrawal of the same size costs.

This shape realises the design intent that new per-month adjustments and asset
types slot in as additional steps/handlers rather than edits to a monolithic loop.

---

## 5. Inputs

### 5.1 User profile (`UserProfile`)

| Field | Default | Notes |
|---|---|---|
| Current age (years) | — (30 in UI) | Required; whole years. |
| Current age (months) | 0 | 0–11; fractional start offset. |
| Retirement age | 67 | Contributions stop (an Altersvorsorgedepot can be the exception, §7.14) / withdrawals begin. |
| End age | 100 | Must be ≥ retirement age and > current age. |
| Currency | `EUR` | Display label only; no FX. |
| Average inflation rate | 2% (UI) / 0.02 (model) | Annual; inflates withdrawal targets. Must be > −100%. |
| Lower / upper bound of the inflation rate | none | Optional, each on its own. Must enclose the rate and be > −100% (§7.15). |
| Debt interest rate | 8% (UI) / 0.08 (model) | Annual rate charged on negative total wealth (debt); compounds monthly. Must be ≥ 0. |

### 5.2 State pension (`StatePension` + UI-derived display)

| Field | Required | Notes |
|---|---|---|
| Current monthly amount (today-value) | Yes | Gross monthly state pension if the user stopped working today. |
| Annual income | Yes (UI) | Drives the read-only pension-points estimate. |
| Monthly growth per working year | Derived | Extra gross monthly pension earned in the *first* additional working year. Computed in `pension.py` from annual income and DRV params; shown read-only. |
| Average annual salary increase | 0.5% (UI) / 0.005 (model) | Compounds the pension earned per working year, so later working years are worth more than earlier ones (§7.6). May be negative; must be > −100%. |
| Start age | Yes | Must be **63–67** inclusive. |
| Annual pension adjustment (*Rentenanpassung p.a.*) | 1% (UI) / 0.01 (model) | Annual growth applied to the accrued pension over time, **independent of price inflation**. When below the inflation rate, the pension loses real value. Must be > −100%. |
| Lower / upper bound of the adjustment | Optional | Each on its own. Must enclose the rate and be > −100% (§7.15). |
| Tax rate | Optional | Defaults to `DRV_BRUTTO_RENTE_STEUERSATZ` when omitted; must be in `[0, 1)`. |

DRV parameters (from `config.json`): `DRV_RENTENABSCHLAG_PRO_JAHR` (early-retirement
penalty per year), `DRV_RENTE_PRO_RENTENPUNKT_EURO`, `DRV_DURCHSCHNITTS_JAHRESENTGELT_EURO`,
`DRV_MAXIMALE_RENTENPUNKTE_PRO_JAHR`, `DRV_BRUTTO_RENTE_STEUERSATZ`.

The UI shows three read-only displays: the computed monthly growth per working
year, the estimated early-retirement penalty for the chosen start age, and the
estimated net pension at start. The penalty is shown separately but applied to
the gross pension by the engine (see §7.6).

### 5.3 Assets (`Asset`)

Each asset row carries a name, a type (`ETF`, `bAV`, `Cash`, `Inheritance`,
`VBLklassik`, `Investment`, `Altersvorsorgedepot`), a current value, an optional annual gain-rate override, a monthly
contribution, an annual **contribution adaption**
(`monthly_contribution_growth_rate`, §7.3), and an `active` toggle. ETF/Cash/bAV
also carry *unrealized gains* in the UI, which is converted to an
`initial_cost_basis = current_value − unrealized_gains`.

ETF, bAV, Cash and Altersvorsorgedepot rows also take an optional lower and upper
bound on the annual gain rate (`annual_gain_rate_lower`, `annual_gain_rate_upper`,
§7.15). The other types have no gain input and therefore no bounds.

**Cash-specific fields:** `notgroschen` (marks the account as a protected
emergency buffer), `notgroschen_keep_inflation` (whether that buffer keeps its
inflation adaption once contributions stop) and `notgroschen_inflation_rate`
(the annual rate used when it does). See §7.13.

**bAV-specific fields:** `bav_strategy` (`transfer`/`income`),
`bav_retirement_age`, `bav_transfer_etf_ratio` (share to ETF; remainder to
Cash). The bAV retirement age is the transfer year for `transfer` and the payout
start age for `income`.

**Inheritance-specific fields:** `inheritance_gross_amount`, `inheritance_age`
(year the event occurs), `inheritance_relationship` (heir class).

**VBLklassik-specific fields:** `vbl_monthly_pension` (gross monthly pension at
the start age, today's euros), `vbl_monthly_growth_per_working_year` (extra gross
monthly pension per additional public-service working year — one Versorgungspunkt
per year, i.e. `VBL_RENTE_PRO_PUNKT_EURO`), `vbl_start_age`, and an optional
`vbl_tax_rate`. VBLklassik holds **no running balance**: like inheritance it has
no balance column and takes no contributions; instead it pays a lifelong annuity
that offsets withdrawals (§7.9). In the UI the user enters either Versorgungspunkte
(× `VBL_RENTE_PRO_PUNKT_EURO`) or a direct euro amount, and a "still in public
service" checkbox toggles the per-working-year accrual.

**Investment-specific fields:** `investment_kind` (`one_time`/`long_term`),
`investment_amount` (the purchase price, i.e. the loan principal when
financed), `investment_age` (the age at which the purchase happens), and — for
`long_term` only — `investment_interest_rate` (annual, on the outstanding loan)
and `investment_monthly_payment`. An investment holds **no running balance**: it
is a planned purchase, not a holding, so it has no balance column and takes no
contributions. What it costs is modelled (§7.12); what it is worth afterwards is
not.

**Altersvorsorgedepot-specific fields** (rules in §7.14): `avd_children` and
`avd_child_benefit_end_age` (the *user's* age when the Kindergeld ends; default
empty, which counts the children in every contribution year),
`avd_marginal_tax_rate` (while working, including Soli; default 0 means the tax
refund is not counted), `avd_contribute_after_retirement` (keep paying in
between an early retirement and the payout start, default off),
`avd_payout_option` (`monthly`/`lump_sum`),
`avd_lump_sum_ratio` (at most 30%), `avd_payout_start_age` (65 to 70, default 67),
`avd_payout_end_age` (at least 85, default 85), and the optional
`avd_payout_tax_rate` and `avd_lump_sum_tax_rate`. The depot holds a running
balance and takes a monthly contribution with its adaption. It has no
*unrealized gains* input, because gains inside it are not taxed separately.

#### Default annual gain rates (`models.DEFAULT_ANNUAL_GAIN_RATES`)

| Asset type | Default annual gain rate |
|---|---|
| ETF | 6.0% |
| bAV | 2.0% |
| Cash | 0.5% |
| Inheritance | 0.0% (no running balance) |
| VBLklassik | 0.0% (no running balance; income annuity) |
| Investment | 0.0% (no running balance; a purchase, not a holding) |
| Altersvorsorgedepot | 6.0% (invested in funds, like an ETF) |

Defaults are configurable per-asset in the UI; the type default is used when no
override is given.

### 5.4 Withdrawals (`WithdrawalPlan`)

- A single **net monthly withdrawal target**, interpreted as the amount the user
  wants to *receive* (the engine grosses it up for ETF tax).
- Allocation strategy: **proportional** to withdrawable asset balances. (The
  `AllocationStrategy` enum exists for future strategies; only `PROPORTIONAL` is
  currently valid.)
- The target is specified in **today's currency** and inflated to each retirement
  month.
- An optional `StatePension` whose net amount offsets the target each month.

---

## 6. Configuration (`config.json`)

Validated on load into frozen dataclasses (`FinevConfig` → `DrvConfig`,
`VblConfig`, `AvdConfig`, `EtfTaxConfig`, `InheritanceTaxConfig`). Fractions are range-checked
`[0,1]`, euro amounts checked non-negative/positive as appropriate.

**VBLklassik** — `VBL_RENTE_PRO_PUNKT_EURO` (gross monthly pension per
Versorgungspunkt, currently **€4.00**) and `VBL_BRUTTO_RENTE_STEUERSATZ` (default
income-tax rate on the gross VBL pension, currently **16%**).

**Altersvorsorgedepot** (`AVD_*`): all statutory figures used in §7.14, with
verbatim excerpts in
[sources/altersvorsorgedepot.md](sources/altersvorsorgedepot.md). Two entries are
planning assumptions instead: `AVD_AUSZAHLUNG_STEUERSATZ` (**16%** on monthly
payouts, the same default as for the other pensions) and
`AVD_TEILKAPITALAUSZAHLUNG_STEUERSATZ` (**30%** on the one-time payment).

**ETF tax** — effective rate = `abgeltungssteuer × (1 + soli + kirchensteuer)`
(currently 25% × 1.055 = **26.25%**); taxable share = `1 − teilfreistellung`
(currently **70%**); annual allowance = **€1,000**.

**Erbschaftsteuer** — per heir class (I/II/III) a Freibetrag plus a **flat**
(non-marginal) rate chosen by which bracket the taxable amount (gross − Freibetrag)
falls into. Thresholds: 75k / 300k / 600k / 6M / 13M / 26M.

| Relationship | Class | Freibetrag |
|---|---|---|
| Ehegatte / Lebenspartner | I | €500,000 |
| Kind / Stiefkind | I | €400,000 |
| Enkel | I | €200,000 |
| Elternteil | I | €100,000 |
| Klasse II (Geschwister, Nichten, Neffen…) | II | €20,000 |
| Klasse III (übrige) | III | €20,000 |

**Privatinsolvenz** — `PRIVATINSOLVENZ_SCHWELLE_EURO` (currently **€100,000**, a
positive amount) is the most negative total wealth a forecast may reach. It is a
config-only constant (no UI control). See §7.11.

---

## 7. Forecast rules

### 7.1 Horizon and timeline

Ages are tracked in months. The forecast runs from `start_age_months`
(`current_age_years × 12 + current_age_months`) through `end_age × 12` inclusive.
Month 0 is the seeded starting state (no cashflow applied); month ≥ 1 runs the
full pipeline. A fractional current age shifts the month-in-year of every row.

### 7.2 Monthly growth rate

`monthly_rate = (1 + annual_rate)^(1/12) − 1`, applied **after** the month's
cashflow events so a contribution earns growth in the same month.

### 7.3 Contributions (pre-retirement)

Each active, non-inheritance asset receives its monthly contribution, added to
both balance and cost basis; the sum is recorded as positive net cashflow.

**Contribution adaption ("Dynamik").** Each asset carries an optional annual
adaption rate (`monthly_contribution_growth_rate`, default 0 = flat) that
adjusts its monthly contribution — typically to keep a savings plan level in
real terms against inflation. The rate may be negative (a shrinking plan) but
must be greater than −100%. The payment for a month is

`monthly_contribution × (1 + rate)^years_elapsed`

where `years_elapsed` is the number of completed years since the forecast start,
so the payment is constant within a year and steps on each **anniversary of the
forecast start** (months 12, 24, …), the same birthday alignment the yearly
display uses. The adapted amount is **floored at zero**: a shrinking plan decays
towards nothing but a contribution never turns into a withdrawal. Contributions
only run pre-retirement, so this floor holds for every month in which the
user is not yet retired. The one exception is an Altersvorsorgedepot that keeps
taking contributions from the ETF and Cash assets after an early retirement
(§7.14); the same floor applies there.

If the state pension's (§7.6) or a VBLklassik pension's (§7.9) start age falls
**before** retirement, the user is still working yet already drawing that pension.
In those gap months the combined net pension is **invested** rather than dropped:
it is added to both the balance and cost basis of a single target asset and
recorded as positive net cashflow. The target is the active ETF with the **highest
annual gain rate**, or — when no ETF exists — the highest-rate active Cash asset;
ties resolve to the lowest index and the target is fixed for the whole run. With
no ETF or Cash asset the income is dropped. From retirement onward the pensions
instead offset the withdrawal target (§7.4 step 2), so they are never counted
twice.

### 7.4 Withdrawals (post-retirement)

1. Inflate the base net target to the current month.
2. Subtract the **net state pension** and the **net VBLklassik pension** (§7.9)
   for the month; floor at 0. Then subtract the **net Altersvorsorgedepot
   payout** (§7.14); what it exceeds the remaining need by is credited to the
   other assets.
3. Determine **withdrawable** assets: ETF and Cash always; bAV only once its
   bAV retirement age is reached. (State and VBLklassik pensions are income, not
   withdrawable balances; a Cash asset marked as a Notgroschen is excluded
   entirely, §7.13, and so is an Altersvorsorgedepot, §7.14.)
4. **Gross up** the net target to cover ETF capital-gains tax on the taxable
   gains portion, accounting for any remaining annual allowance (`_gross_up_withdrawal`).
5. Allocate the grossed-up amount **proportionally** by balance across
   withdrawable assets, capped at the total available (each balance floors at 0).
6. Reduce each asset's cost basis proportionally to the fraction withdrawn.
7. Tax the ETF taxable gains beyond the remaining allowance at the effective
   rate; record taxes and net cashflow.
8. If the assets could not cover the full net target, the unmet remainder is
   **borrowed**: it is added to the running debt and recorded as net cashflow, so
   total wealth is allowed to go below zero (see §7.11).

### 7.5 ETF withdrawal tax

Applies only to the ETF gains portion of a withdrawal:

- gains ratio (per ETF, balance > 0): `max(0, (balance − cost_basis) / balance)`
- taxable gains: `gains_portion × taxable_share` (×0.70)
- the annual allowance (€1,000) is consumed first each calendar year; only the
  excess is taxed
- tax: `taxable_after_allowance × effective_rate` (×0.2625)

The allowance resets at the start of each forecast year.

### 7.6 State pension

For months at/after the start age:

```
accrued       = current_monthly + accrued_growth(working_years)
gross(month)  = accrued × adjustment_multiplier(month) × (1 − rentenabschlag × (67 − start_age))
net(month)    = gross(month) × (1 − tax_rate)
```

`accrued_growth` (`pension.accrued_pension_growth`, shared by the engine and the
read-only UI estimate) compounds each working year's earnings with the
**average annual salary increase** *g*, since a year's pension points scale with
that year's salary:

```
accrued_growth(t) = growth_per_working_year × ((1 + g)^t − 1) / g      (g ≠ 0)
                  = growth_per_working_year × t                        (g = 0)
```

`adjustment_multiplier(month)` compounds the **annual pension adjustment**
(*Rentenanpassung p.a.*, default 1%) over the months since the forecast start —
**not** price inflation. The withdrawal target itself remains inflation-indexed
(§7.4), so when the adjustment rate is below inflation the pension's real value
erodes over time.

`working_years` is the working time accrued **so far**, capped at retirement:
`(min(age, retirement) − current) / 12`. From retirement onward this equals the
full current→retirement window; when the pension starts **before** retirement it
grows month by month through the gap, so the pension is not credited with working
years the user has not yet worked. `tax_rate` defaults to
`DRV_BRUTTO_RENTE_STEUERSATZ`. From retirement onward the net amount reduces the
withdrawal target (§7.4 step 2); in any months where the pension starts before
retirement, the same net amount is instead invested while still working (§7.3).
The display-only estimates in `pension.py` mirror this for the UI but are computed
independently.

### 7.7 bAV strategies

- **Transfer:** across the 12 months of the `bav_retirement_age` year, transfer
  an equal monthly fraction (`1 / remaining_months`) of the bAV balance. The
  gains portion is taxed at the full effective rate (no Teilfreistellung), and the
  net transfer is split to ETF/Cash by `bav_transfer_etf_ratio`. A transfer
  requires at least one ETF target (if ratio > 0) and one Cash target (if ratio
  < 1).
- **Income:** from the `bav_retirement_age`, pay out the bAV's monthly gains as
  income, taxed at the full effective rate; the principal is **frozen** (does not
  compound) in payout months. Before that age, it compounds normally.

### 7.8 Inheritance

At the configured `inheritance_age` (in the matching month), an active inheritance
asset with a positive gross amount triggers an event: Erbschaftsteuer is computed
by relationship (§6), and the **net** proceeds are credited to ETF assets (or
Cash if no ETF exists), increasing both balance and cost basis. Inheritance
assets hold no running balance and are excluded from output columns.

### 7.9 VBLklassik pension

For each active VBLklassik asset, from its `vbl_start_age` onward:

```
working_years = (min(age, retirement) − current) / 12   (accrued so far, as §7.6)
gross(month)  = vbl_monthly_pension + working_years × vbl_monthly_growth_per_working_year
net(month)    = gross(month) × (1 − tax_rate)
```

`tax_rate` defaults to `VBL_BRUTTO_RENTE_STEUERSATZ` (fully income-taxed). From
retirement onward the combined net VBL pension across all active VBLklassik assets
reduces the withdrawal target (§7.4 step 2); for any months where a VBL pension
starts before retirement, that net amount is instead invested while still working
(§7.3). Unlike the state pension, the VBL pension is
**not inflation-compensated** — it stays nominal at its today's-euro value, so its
real value erodes against the inflation-indexed withdrawal target — and **no
early-retirement reduction** is applied. The per-working-year growth models the
"still in public service" option as one Versorgungspunkt earned per working year.

### 7.10 Asset activation toggle

Deactivating an asset (`active = false`) excludes it from contributions,
withdrawal allocation, transfers, and as a transfer/inheritance target — it is
treated as a zero balance — while its row and configuration remain in the UI and
persisted cache, so it can be re-activated to compare scenarios.

### 7.11 Debt and Privatinsolvenz (negative total wealth)

When a month's withdrawal exceeds the available assets, the unmet net need is
booked as **debt** — a running, non-negative balance held in engine state. Total
wealth is the asset sum **minus** this debt, so it may go negative once assets
are exhausted. Each month any outstanding debt compounds by the monthly
equivalent of the profile's `debt_interest_rate` (`_apply_debt_interest`). Net
inheritance proceeds **repay** outstanding debt before the remainder is invested.
Debt is not a separate output column; it is reflected only in a reduced (possibly
negative) `total`.

**Privatinsolvenz floor.** As the last step of each month, the debt is capped so
that total wealth cannot fall below `-PRIVATINSOLVENZ_SCHWELLE_EURO` (§6):
`_apply_insolvency_floor` sets `debt = min(debt, asset_total + floor)`. Because
the cap is applied to the carried-over state (not just the output row), a capped
debt **stops compounding** — so it stays pinned at the floor while insolvent, yet
a later inheritance large enough to repay the capped debt can lift the forecast
back into the green. A forecast may therefore enter Privatinsolvenz, escape via
an inheritance, and re-enter it later; the total stays at the floor for any span
where no rescue follows, including permanently once none can.

### 7.12 Investments (planned purchases)

An `Investment` asset is something the user plans to buy, not something they
hold. Active investments with a positive amount are handled by
`_apply_investments` in **both** the pre- and post-retirement phase:

- **One-time** (`one_time`): in the month the user reaches `investment_age`, the
  full `investment_amount` is raised from the assets via `_draw_from_assets` —
  the same gross-up, proportional allocation and ETF capital-gains tax as a
  withdrawal — and any part the assets cannot cover is borrowed as debt (§7.11).
- **Financed** (`long_term`): in that month the purchase is paid by a **loan** of
  `investment_amount`; no money moves through the portfolio, only the liability
  appears. From the next month on the outstanding balance accrues interest at
  the monthly equivalent of `investment_interest_rate`, and
  `investment_monthly_payment` (or the remaining balance, whichever is smaller)
  is raised from the assets and applied to it. Payments stop the month the loan
  reaches zero.

Outstanding loans are subtracted from `total` alongside debt, so taking on a
loan lowers total wealth at once and each payment is wealth-neutral except for
the interest — the true cost of financing. Loan terms that cannot repay the loan
(a payment at or below the first month's interest) are **rejected** by
`_validate_assets` rather than projected forever; an inactive investment is
zeroed by the UI conversion so a hidden what-if row can never block a forecast.

**What is not modelled:** the value of the thing bought. Neither kind creates an
asset, appreciates, or depreciates — the forecast answers "what does this
purchase cost me?", not "what is my net worth including the house?".

### 7.13 Notgroschen (protected emergency buffer)

A Cash asset can be marked as a **Notgroschen**: the safety buffer a user keeps
so a long bear market can be ridden out by spending cash instead of selling ETFs
at a loss. The forecast models the *existence and upkeep* of that buffer, not
the bear-market strategy itself — no withdrawal is ever rerouted to it, and no
extra ETF return is assumed from having it.

- **Never withdrawn from.** A Notgroschen is excluded from
  `_withdrawable_indices`, so neither the retirement withdrawal (§7.4) nor an
  investment payment (§7.12) can touch it. A need it could have covered is
  borrowed instead, so the buffer stays intact even while debt accrues.
- **Not an allocation target.** It is excluded from the Cash target pool, so bAV
  transfers, pre-retirement pension income and inheritance proceeds go to other
  ETF/Cash assets — money routed into the buffer could never come out again. A
  bAV transfer with `bav_transfer_etf_ratio < 1` therefore still requires a
  regular Cash asset and fails loudly without one.
- **Pre-retirement** it behaves like any Cash asset: it takes its monthly
  contribution and adaption (§7.3).
- **In retirement** contributions stop, and the user picks one of two
  behaviours with `notgroschen_keep_inflation`. Unset (the default), the buffer
  is simply left alone: nominal, so it slowly loses real value. Set, with a
  positive `notgroschen_inflation_rate`, `_apply_notgroschen_topup` moves enough
  from the other assets
  each month that the buffer ends the month at
  `balance × (1 + monthly rate)` after its own growth — i.e. the top-up is
  `balance × ((1 + monthly_rate) / (1 + monthly_gain_rate) − 1)`, floored at
  zero, so a buffer already out-earning the requested rate needs nothing. The
  top-up is **discretionary**: it is skipped in any month the remaining
  withdrawable assets cannot cover it, so buffer upkeep never creates debt.
- **Accounting.** The top-up is an *extra* draw on top of the month's
  withdrawal, so keeping the buffer level really does cost capital and can
  trigger ETF capital-gains tax. It is not spending, though: the money moves
  between the user's own assets, so `net_cashflow` reports the withdrawal alone
  and only the tax the draw incurred lands in `taxes` (the same split
  §7.7's bAV transfer uses).

### 7.14 Altersvorsorgedepot

The legal basis is collected in
[sources/altersvorsorgedepot.md](sources/altersvorsorgedepot.md). The user must
be eligible for the subsidy (§§ 10a, 79 EStG): mainly people with compulsory
statutory pension insurance, civil servants and equivalent groups, compulsory
members of professional pension schemes, and, below 67, the self-employed who
file a tax return. The app does not check this. The smaller allowance for
indirectly eligible spouses (at most 175 EUR) is not modelled.

**Contributions** run until retirement or the payout start, whichever comes
first; with `avd_contribute_after_retirement` they run until the payout start
(see below). A plan above 6,840 EUR a year is rejected. When the annual adaption grows
past that amount, each contribution year is capped at it and the asset row says
from which forecast year on, if that happens before the contributions stop.
The adaption steps with the contribution year, one month later than for the other
asset types (§7.3), so all twelve payments of a contribution year are equal.

**State support** is computed per contribution year on what was actually paid:

```
grundzulage  = 50% × min(paid, 360) + 25% × (min(paid, 1800) − 360, if positive)
kinderzulage = children × min(paid, 300)
bonus        = 200 once, if younger than 25 when the contribution year starts
tax refund   = max(0, marginal rate × (min(paid, 1800) + grundzulage + kinderzulage)
                      − grundzulage − kinderzulage)
```

Below 120 EUR a year there is no allowance and no bonus. The allowances go into
the depot. The refund goes to the person, so it repays debt first and is then
credited to the ETF assets (or Cash), like an inheritance. The bonus stays out of
the refund formula (§ 10a Abs. 1 Satz 6 EStG). A depot that starts with money in
it gets no bonus, because its first contribution year has passed.

The asset row states what the first contribution year brings, computed by the
same functions as the forecast (`altersvorsorge.first_year_support`) from the
current age and the retirement age. It says so when children are entered without
an end age for the Kindergeld, when that age is already reached, and when no
marginal tax rate is entered, so the refund is not counted.

**Contributions after an early retirement** (`avd_contribute_after_retirement`,
off by default). With the switch on, contributions continue from retirement until
the payout start. There is no salary left, so each one is taken from the active
ETF and regular Cash assets by balance weight, never from a bAV or a Notgroschen.
The sale goes through the same function as a withdrawal (`_sell_assets`), so it
costs capital-gains tax on top of the contribution. Without a retirement before
the payout start the switch changes nothing, and the row says so.

The order within such a month is:

1. inheritance proceeds,
2. living costs (the withdrawal need),
3. the Notgroschen top-up,
4. purchases and loan payments,
5. the depot contribution,
6. the year settlement, if a contribution year ends,
7. bAV transfer and bAV income, growth, debt interest and the insolvency floor.

The contribution comes after everything the user has to pay, because it is
voluntary. It also comes after the top-up: the emergency buffer is there for the
months in which money is short, and the depot is locked. Nothing is paid in while
there is debt. The forecast does not repay debt from savings, so an overdraft from
before retirement can block all of these contributions even next to a large ETF;
the row names this rule. An investment loan that is being repaid does not count as
debt here. If the ETF and Cash assets cannot cover the contribution, they are sold in
full and the depot gets exactly what is left after tax. So a contribution never
borrows in its own month. It does lock money away, though, which can bring a
later shortfall forward.

The contribution is an internal transfer like the Notgroschen top-up (§7.13):
`net_cashflow` shows only the living costs, and the tax on the sale is in `taxes`.
Annual adaption, the yearly maximum, the contribution year and the state support
do not notice the retirement: a year that began with payments from the salary is
completed with payments from the assets and settled once. In the month of the
payout start nothing is paid in, the last year is settled, and the payout begins.

**Locked balance.** Withdrawals, purchases, loan payments and Notgroschen top-ups
never touch the depot, before or during the payout.

**Payout** has two options. With `monthly`, the whole capital is paid out in
monthly instalments. With `lump_sum`, up to 30% of the capital is paid out at
once in the first payout month and the rest in smaller instalments. The
instalment is `remaining capital / remaining months`, set at the start and
reviewed every twelve months. That is 100% where the law asks for at least 80%,
at a review interval shorter than the three years it allows. The rest keeps
earning the gain rate, and the last instalment pays out everything that is left,
so the depot is at exactly zero when the user reaches the end age. A payout that
began before the forecast start continues without another one-time payment. A
plan that ends less than two months after the current age is rejected, because no
monthly payout would be left to simulate.

**Where the money goes.** The net one-time payment is credited like the refund,
before and in retirement: it repays debt, and the rest goes to the ETF assets by
balance weight (in equal parts if all are empty), or to Cash without any ETF. This
happens before the growth step, so it earns that month's gain. The row says so.
The net instalment covers the withdrawal need that is left after the pensions;
any surplus, and the whole instalment before retirement, is credited the same
way. Depot money is therefore never lost. An active depot without any ETF or
regular Cash asset to receive it is rejected, and so is a second active depot,
because the subsidy is granted per person.

**Tax on payouts.** Capital resting on subsidised contributions, allowances and
their gains is taxed in full at the rate for that kind of payout (§ 22 Nr. 5
Satz 1 EStG). Contributions above 1,800 EUR a year, and years in which neither an
allowance nor a refund was granted, are tracked as unsubsidised capital: only
their gain is taxed, and only half of it once the contract has run for twelve
years (Satz 2 Buchstabe c). Each payout contains both kinds in proportion.

**Simplifications** and the direction in which they err:

| Simplification | Effect on the forecast |
|---|---|
| A contribution year is twelve payments from the forecast start, not a calendar year. | Small, either way; the ages for the bonus and the Kindergeld are checked at the start of that year. |
| The first payment falls one month after the forecast start and the month of the stop has none, so the last contribution year is short: eleven payments when the contributions stop on a full year. | Slightly too low: 150 EUR a month brings 502.50 EUR of allowance in that year instead of 540 EUR, and 10 EUR a month falls below the 120 EUR minimum. |
| One Kindergeld end age applies to all children. | Too high if you enter the age for the youngest child, too low for the oldest. |
| Allowances and refund are credited at the end of the contribution year; in reality they arrive after an application or a tax return. | Slightly too high. |
| The allowances and limits stay nominal for the whole forecast. | Follows current law; lower real value over time. |
| With contributions after an early retirement, the state support is assumed to continue. Legally it generally requires eligibility, for example compulsory statutory pension insurance (§§ 10a, 79 EStG). | Too high if the user is no longer eligible. |
| The entered marginal tax rate is used unchanged for contributions after retirement. | Tax refund too high if the rate is lower then. |
| A starting balance counts as fully subsidised. | Tax too high if part of it was not. |
| The forecast start counts as the date the contract was signed. | Tax on unsubsidised gains too high for a contract that is older. |
| Contributions without support are reclassified without their gains of the same year. | Tax marginally too high. |
| Flat tax rates instead of the progressive tariff. | Depends on the rates entered; the one-time payment has its own rate for this reason. |
| One constant gain rate, also in the payout phase. | Too high if the depot is moved to safer assets with age, as the standard depot does. |
| The payout cannot start before 65, although the law allows it with an earlier statutory pension. | None for other users. |
| Two contracts are legal but only one depot can be active. | Contributions above 6,840 EUR a year cannot be modelled. |

### 7.15 Range of the total (worst and best case)

The user can put an optional lower and upper bound around three kinds of rates:
the annual gain of each ETF, bAV, Cash and Altersvorsorgedepot asset, the annual
pension adjustment, and the average inflation rate. `uncertainty.total_range` then
reruns the deterministic forecast for two cases, each for the whole horizon and
with every bounded rate at its end at once:

| Case | Gain of every asset | Pension adjustment | Inflation |
|---|---|---|---|
| Unfavourable | lower bound | lower bound | **upper** bound, because withdrawals grow with it |
| Favourable | upper bound | upper bound | **lower** bound |

A missing bound keeps the normal rate, so bounds can be one-sided. The result is a
worst and a best case within the user's own bounds. It is not a confidence interval
and says nothing about how likely a result is.

- **The forecast is unchanged.** `forecast_wealth` validates the bounds but never
  uses them; its frame has the same columns and values with and without them. A run
  is skipped when its rates equal the normal ones, so a forecast without bounds
  costs nothing extra.
- **The range always contains the forecast.** The edges are, month by month, the
  lowest and the highest total of three runs: the forecast and the two cases. This
  matters because a better rate does not raise the total in every plan. Example: an
  inheritance is split across the ETFs by balance, so a better rate for a weak ETF
  draws money away from a stronger one, and the favourable run can end below the
  forecast. Only these three runs are compared. Where the total does not move in one
  direction with a rate, a mix of rates inside the bounds can lie slightly outside
  the range.
- **Validation.** Lower bound ≤ rate ≤ upper bound, and both bounds > −100%. Without
  an own gain rate, the type default is compared. If the user later moves the rate
  past a bound, the forecast is refused with a message that names the asset or field,
  the rate and the bound. Bounds of inactive assets have no effect and are not
  checked.
- **Type changes.** When a row gets another type and its gain rate moves to the new
  type's default, its bounds are dropped, because they belonged to the old rate.
- **What stays fixed.** The retirement adaption of a Notgroschen (§7.13) is a rate of
  its own, not the average inflation rate. It has no bounds and is the same in all
  three runs. Contributions, their adaption, loan and debt interest, tax rates and
  the salary increase also keep their values.

---

## 8. Outputs

`forecast_wealth()` returns a pandas `DataFrame`, one row per month, with columns:

| Column | Description |
|---|---|
| `month_index` | 0-based month from forecast start. |
| `age_years`, `age_months` | User age at that row. |
| `net_cashflow` | Net received (−)/contributed (+) that month, after taxes. Of the payouts of an Altersvorsorgedepot only the part spent on the withdrawal need appears, since the rest moves between the user's own assets. |
| `taxes` | Total tax deducted that month (ETF + bAV + inheritance + Altersvorsorgedepot payouts). VBL/state pension tax is reflected via the reduced net withdrawal, not this column. |
| `depot_subsidy` | Allowances and tax refund of an Altersvorsorgedepot in the month they are credited (§7.14). Only present while such a depot is active, so other scenarios keep their columns. |
| *per-asset* | Balance for each balance-holding asset (column = asset name); inheritance, VBLklassik and investments hold no balance and have no column. |
| `total` | Sum of all balance-holding asset balances, minus any outstanding debt and any unpaid investment loan (§7.12). The debt part is floored at the Privatinsolvenz threshold (§7.11); a running investment loan can take the reported total below it. |

The range of the total (§7.15) is a separate frame with the columns `lower` and
`upper`, one row per month. It feeds the chart and the summary line only. The table,
the CSV export and the CLI show the forecast alone.

Presentation layers derive a **yearly** view for the chart, table, and console
output:

- `ui_view.yearly_display_frame` samples each **birthday** (`age_months == 0`),
  plus the forecast's first month so today's balance is always shown. Sampling
  by age rather than by month offset keeps each row's value at exactly the age
  it is labelled with when the forecast starts mid-year (e.g. at 25y1m the
  next row is age 26, eleven months later, not 26y1m). `year_index` counts
  age-years since the first row. `depot_subsidy` arrives in one month of the year
  that depends on the forecast start, so its column holds the sum over the twelve
  months up to the row ("State subsidy p.a."). When the contributions stop, the
  short last contribution year can fall into the same twelve months as the full one
  before it and adds to it. The column is not plotted.
- `cli.summarize_yearly` groups by `age_years` and takes the **last** month of
  each age-year, so its rows are end-of-age-year balances. Net cashflow, taxes
  and `depot_subsidy` (if present) are summed over the age-year.

---

## 9. User interfaces

### 9.1 Web app (NiceGUI)

`mise run app` launches `python -m finev.app`, which serves the page at `/` on the
first free port from 8081 (override with `WEALTH_APP_PORT`). The page
(`_WealthPage`) follows the page frame of the `claude_artifact_templates` design
system, with petrol in place of its indigo accent:

- **Top bar** (`ui.header`, 56px, always visible): the logo and a two-line title
  in the accent color on the left; **File**, **Export**, **About**, the
  **color-scheme toggle** and the **language toggle** on the right, as bordered
  secondary buttons. Below 560px the labeled actions show only their icon (with
  an `aria-label`), so the bar stays on one row.
- **Section rail** (220px, left): one link each for Profile, State pension,
  Assets, the forecast chart and the yearly table. A link scrolls its section
  into view inside that section's own scroll frame and is marked with
  `aria-current`; scrolling a frame updates the mark. The link also moves keyboard
  focus to its section, so Tab continues there. Below 1360px the rail is a drawer
  behind a menu button: opening it focuses the current link; Escape (back to the
  button), a link, a click outside or tabbing out of it closes it.
- **Lab panel**: the input cards (Profile, State pension, Assets with an
  add/reset control and per-row editors) on the left, 460px wide, and the
  outputs on the right: the summary label with a **log-scale toggle**, the
  ECharts line chart and the yearly table, whose last column (the total) stays
  in view while the others scroll sideways. A shadow on its left edge marks
  columns hidden under it.
  Longer asset rows are split into groups: an Altersvorsorgedepot has the
  sub-headings "State subsidy" and "Payout phase", each with its own help icon,
  smaller than the panel titles and set apart by a hairline.

The inputs and the outputs fill the height below the top bar and **scroll
independently**: each is its own scroll frame (`.fev-frame`), so a tall input
column (many asset rows) does not push the chart/table out of view and the page
never scrolls as a single block. Below 800px the two stack in one column and the
panel scrolls as a whole. The ECharts chart is pinned to its fixed 500px height
(`shrink-0`) so flexbox does not collapse it inside the scroll frame.

A **log-scale toggle** (a `ui.switch` next to the summary label) switches the
capital (y) axis between a linear and a logarithmic scale live —
`set_log_scale` swaps the `yAxis` config (`ui_view.chart_y_axis`), re-runs the
forecast to rebuild the series, and persists the choice to the autosave cache
(`log_scale` key, restored via `ui_state.load_log_scale`) — all without a reload.
In log view the visible axis bottom stays at 1000 € (`LOG_SCALE_Y_AXIS_MIN_EUR`).
Independently, `ui_view.chart_series` **clamps** every value up to a 1 € minimum
(`LOG_SCALE_VALUE_FLOOR_EUR`) only so the logarithmic axis stays well-defined — a
log scale cannot represent values ≤ 0. Because the value floor (1 €) is far below
the axis bottom (1000 €), a falling series descends past the 1000 € gridline and
slides off the bottom of the chart on its own, instead of throwing on a
non-positive value. Text and number inputs commit on **Enter or blur** (leaving
the field) before re-running the forecast — typing never re-renders the outputs,
so the cursor is never thrown out of a field mid-edit (`ui._commit_on_enter`
wires both events; the bound value stays synced live, so any other action still
sees the latest text). Non-text controls
(type/strategy/active/relationship selects and checkboxes, add/remove, reset)
update immediately.

The browser tab uses a bundled SVG favicon (`src/finev/static/favicon.svg`, a
rising-trend arrow), loaded via `ui_view.favicon_svg()` and passed to `ui.run`.
The same artwork is rendered inline as the navbar logo and inside the About
window via `ui_view.inline_logo_svg()`, which rescales the icon's fixed root
dimensions to its container.

The navbar's **About** action opens a window showing the application version
(e.g. `v0.1.0`), sourced from `ui_view.version_label_text()` →
`greet.get_version()`, and the long disclaimer.

**Disclaimer**: a muted line between the summary row and the chart states that
the results are for information only, without guarantee and used at the user's
own risk. It is always shown and cannot be dismissed. Both texts live in
`finev.i18n` (`disclaimer.*`); the CSV export and the CLI do not carry them.

**Layout width and color scheme** default from `ui_config.json` via
`ui_config.get_ui_config()`. `MAX_WIDTH_PX` caps the centred content width (in
pixels; `0` means full width — the historical behaviour), applied as a
`max-width` CSS declaration on the content right of the section rail. `COLOR_SCHEME` is one of
`auto` | `light` | `dark` and is applied through `ui.dark_mode(...)`: `dark`/
`light` force a fixed scheme, while `auto` defers to the operating
system/browser preference (the `prefers-color-scheme` media query), so the app
follows the user's Windows/macOS/Linux light-or-dark setting.

A navbar **color-scheme toggle** (an icon button, left of the language toggle)
lets the user cycle `auto → light → dark` live — `set_color_scheme` updates the
page's `ui.dark_mode` element without a reload, swaps the button icon, and
persists the choice to the cached state (alongside the language) so it survives a
reload; `ui_config.json` provides only the default.

**Theme.** `static/theme.css` (loaded by `ui_view.theme_css`, injected via
`ui.add_head_html`) defines the design tokens as CSS custom properties: neutral
surfaces, inks, borders, the petrol accent (`--brand`: `#0f766e` in light,
`#38b8ac` in dark) and the chart series colors. Raw colors appear only in its
token blocks. The dark values are set under Quasar's `body--dark` class, so
everything follows the active scheme, including auto-resolved dark. Quasar's own
`--q-primary` points at `--brand`, which moves inputs, switches and checkboxes to
petrol. Every ink and the accent keep a WCAG contrast of at least 4.5:1 on every
surface of both schemes (checked in `test_ui_theme.py`). The font stack names
Figtree first (used only where it is installed), then Roboto, which NiceGUI serves
locally; the app loads nothing from an external host.

**Range of the total.** While a bound is set (§7.15), a transparent area in the
color of the total line lies behind all lines, without border, symbols or a legend
entry of its own. `ui_view.yearly_total_range` samples it at the rows of the yearly
view, and `ui_view.add_total_range` appends it as an ECharts **custom series** that
`fevRenderRange` in `static/frame.js` draws as one closed shape. A stacked area (lower
edge plus difference) was ruled out: stacking adds up values, which is wrong on a log
axis, and ECharts stacks negative and positive values separately, so it breaks with
debt. The shape maps both edges through the axis itself, so it works on both scales
and is clipped to the plot area. On the log axis its values get the same 1 € minimum
as the lines. It uses the same curve as the smoothed lines, so an edge without a
bound runs exactly along the total line.

The area shares the name of the total line, so ECharts gives both one color (in both
schemes) and one legend entry that hides and shows them together. It comes last, so
no line changes its color. The total's tooltip entry reads
`1,670,724 (940,799 to 2,241,062)`, the area itself has no entry, and the tooltip
stays inside the chart. The summary line adds the range at the end age. Without
bounds, the chart options are the same as before. NiceGUI merges chart updates by
position unless the number of series changes, so `frame.js` replaces the options
whenever the kind or name of any series changes, and carries over which series the
user has hidden.

The bound inputs sit in one half-width cell next to their rate, are empty by default
and show "optional". Below 560px the rate and its pair of bounds take a full row
each, so the labels stay readable. The chart title has a help icon that explains the area.

**Chart colors.** ECharts paints on a canvas and cannot read CSS variables, and
Python does not know the scheme `auto` resolves to. `static/frame.js` therefore
builds an ECharts theme from the active tokens in the browser and applies it with
`setTheme` once the chart exists and whenever `body--dark` changes; a theme, unlike
options, survives the option updates of a forecast run. Series hidden through the
legend stay hidden across a scheme change. Series take the eight
`--series-*` colors in column order; from the ninth on the colors repeat with a
dashed line (`ui_view.chart_series`). The same script drives the section rail.

Each input panel (Profile, State pension, Assets) carries a single **`?` help
icon** in its header instead of a tooltip per field. Resting on the icon reveals
a concise read-me describing that panel's parameters. The icon and its tooltip
are rendered by the `_panel_header(title, help_text)` helper in `ui.py` (a
`ui.icon` anchor, which — unlike an input — does not duplicate its DOM `id`, so
exactly one tooltip shows). The help text lives in the `finev.i18n` catalog under
`panel.*.help` keys, so both English and German are covered and `i18n` stays the
single source of user-facing strings. The tooltip uses a **1.5 s show delay**
(`ui._TOOLTIP_DELAY_MS`, applied once via the Quasar `Tooltip` class default
prop) so help appears only on a deliberate pause, not while sweeping across the
form, and is styled for readability — capped at `_HELP_MAX_WIDTH_CH` (40)
character widths so long text wraps to a narrow column, and set to
`_HELP_FONT_SIZE_PX` (16px, +2 over Quasar's default). The width cap is enforced
by an `!important` stylesheet rule (`_help_tip_css`, keyed on the
`finev-help-tip` class) because Quasar's tooltip position engine writes its own
inline `max-width` (95vw) that would otherwise override a plain inline style.

The current working state is autosaved to a local JSON cache
(`.cache/finev/wealth_state.json`, or `WEALTH_APP_STATE_PATH`) after every
successful forecast. Deleting an asset is saved even when the remaining inputs
are invalid, so the deleted row does not return on reload.

If this file is damaged (not a JSON object, or a value of the wrong type), the
app starts with the default values and says so. It first renames the file to
`wealth_state.damaged.json` in the same folder, because the next autosave would
replace it. Later damaged files get a number (`wealth_state.damaged-2.json` and
so on), so no kept file is ever replaced. The message stays until the user closes
it, and it waits for the first page that a browser really opens.

If the file cannot be read (for example no permission) or cannot be renamed, the
app leaves it in place and turns autosave off for that page. Reset then keeps the
file, and the language cannot be switched, because that needs a reload.

A state without any asset is valid: the inputs load and the forecast says that it
needs at least one asset. Values too large to calculate with give an error
message.

### 9.1.0 Language toggle (i18n)

The navbar carries an **EN/DE** toggle that switches the user-facing UI between
**English** (the default) and **German**. All user-facing strings — navbar,
dialogs, card and field labels, the asset-row editors, the forecast table column
headers, the state-pension/forecast summary lines, and notifications — are
resolved through `finev.i18n`: a pure catalog keyed by `(language, key)` with a
lookup that falls back to English and then to the raw key, so a missing
translation degrades gracefully. The `_WealthPage` controller holds the active
language and a bound translator (`make_translator`). Switching language persists
the choice into the autosave cache (a top-level `language` key) and reloads the
page so every widget is rebuilt by the translator; the choice therefore survives
reloads. The default on first load (no cache) is English. Currency/number
formatting is **not** localized in this iteration (amounts remain
`1,234 EUR`-style); locale-aware number formatting is a possible follow-up.

### 9.1.1 Settings profiles

The navbar's **File** action opens a window that lets the user save the current
settings under a name (e.g. one per family member), then reload or delete any
saved profile. This supports planning for several people without separate
accounts. Names are normalized to a safe slug (`[a-z0-9_-]`), which also prevents
path traversal.

Storage goes through the `ProfileStore` abstraction so the backend is
swappable. The default `LocalDiskProfileStore` writes one JSON file per profile
under `.cache/finev/profiles/` (override the directory with
`WEALTH_APP_PROFILES_DIR`); the saved payload is the same snapshot used by the
autosave cache (`assets`/`profile`/`withdrawal`, plus the `language`
preference). Loading a profile repopulates the inputs and re-runs the forecast
(the active language is taken from the autosave cache, not changed on profile
load). A damaged profile is rejected as a whole: an error names the problem, the
current inputs stay as they are and autosave goes on. A future S3/database
backend only needs to implement `list_profiles` / `save_profile` /
`load_profile` / `delete_profile`.

### 9.1.2 CSV export

The navbar's **Export** action recomputes the forecast for the current inputs
and downloads the **detailed** result as a CSV via the browser's download folder.
Unlike the on-screen table (a rounded, yearly-sampled view), the export is the
full engine output: one row per month and every computed column (`month_index`,
`age_years`, `age_months`, `net_cashflow`, `taxes`, the monthly `depot_subsidy` of
an Altersvorsorgedepot, the per-asset balances, and
`total`). The inputs are assembled once by `_WealthPage._build_forecast_inputs`
(shared with the live forecast), serialized by `ui_view.forecast_csv`, and named
by `ui_view.export_csv_filename` (a timestamped `wealth-forecast-…csv`). To keep
the file frugal, `forecast_csv` rounds the EURO-valued columns to whole-euro
integers (the `month_index`/`age_*` columns are already integers). Invalid
inputs surface as a negative notification and emit no download.

### 9.2 CLI

`mise run run` runs `cli.run()`: the same default scenario the web app starts
with (see §9.3), printed as a yearly summary table of per-asset balances, total,
taxes, and net cashflow. Only balance-holding assets get a column
(`cli.balance_asset_names`), so the inheritance and the planned purchase show up
through their effect on the totals rather than as columns of their own.

### 9.3 Default scenario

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

---

## 10. Functional requirements

| # | Requirement |
|---|---|
| FR1 | Monthly forecast of each asset balance and the portfolio total from current age to end age, using type-default gain rates where no override is given. |
| FR2 | Pre-retirement monthly contributions per asset, applied (contribution then growth) until the retirement month (FR23 is the exception). |
| FR3 | Post-retirement net withdrawal target deducted proportionally across withdrawable assets; individual balances floor at zero, while any unmet need is borrowed so total wealth may go negative. |
| FR4 | German ETF capital-gains tax (26.25% on 70% of gains) with the €1,000 annual allowance; net cashflow reflects tax; withdrawals are grossed up to the net target. |
| FR5 | Configurable default gain rates with per-asset overrides. |
| FR6 | Inflation-adjusted withdrawal targets from today's currency to each retirement month. |
| FR7 | bAV transfer at a configurable single retirement age (+ ETF ratio) and bAV monthly-gains income; bAV gains fully taxed at 26.25%. |
| FR8 | State-pension stream starting at age 63–67, with earned growth compounded by a configurable average annual salary increase (default 0.5%), a configurable annual pension adjustment (*Rentenanpassung p.a.*, default 1%) applied independently of price inflation, early-retirement reduction, and configured tax rate; net pension offsets withdrawals. |
| FR9 | Inheritance events at a configured age, taxed by Erbschaftsteuer class/Freibetrag; net proceeds credited to ETF (then Cash). |
| FR10 | Per-asset activation toggle for what-if scenarios; deactivated assets excluded from calculations but preserved and persisted. |
| FR11 | Inputs validated at the boundary (`forecast.py` validators, `config.py` on load, `ui_state` coercion); invalid inputs fail loudly. |
| FR12 | When withdrawals exhaust the assets, the unmet need is borrowed so total wealth can go negative; the debt compounds monthly at the configured annual debt interest rate and is repaid by net inheritance proceeds. |
| FR13 | Total wealth (excluding any outstanding investment loan, which is secured borrowing rather than an overdraft) is floored at the configured Privatinsolvenz threshold (`-PRIVATINSOLVENZ_SCHWELLE_EURO`); the capped debt stops compounding, so a later inheritance can repay it and lift the forecast back out of insolvency, and the total stays at the floor for any span without such a rescue. |
| FR14 | The user can save the current settings as a named profile, list saved profiles, load one back into the UI, and delete one. A damaged profile is rejected with an error and changes no input. Profiles are persisted through the swappable `ProfileStore` abstraction (local disk by default); names are normalized to a safe slug. |
| FR15 | VBLklassik occupational pension as a lifelong, income-taxed annuity from a configurable start age that offsets withdrawals; entered as Versorgungspunkte (× `VBL_RENTE_PRO_PUNKT_EURO`) or a direct euro amount, with an optional "still in public service" accrual of one point per working year. The VBL pension is not inflation-compensated and holds no balance column. |
| FR16 | The web UI can be displayed in English (default) or German via a navbar language toggle. All user-facing text is resolved through the `finev.i18n` catalog with English→key fallback; the chosen language is persisted in the autosave cache and restored on reload. |
| FR17 | Per-asset annual contribution adaption (default 0%, may be negative, entered in 0.1% steps in the UI): the monthly contribution steps once per forecast year and is floored at zero, so a pre-retirement contribution is never negative. |
| FR18 | Investment assets: a planned purchase at a configurable age, either paid in one go or financed by a loan at a configurable interest rate and fixed monthly repayment. Purchases and repayments are raised from the assets like a withdrawal (tax and borrowing included); outstanding loans reduce total wealth; unrepayable loan terms are rejected. |
| FR19 | A Cash asset can be marked as a Notgroschen: never withdrawn from, never an allocation target, and contributed to normally before retirement. A second toggle chooses what happens in retirement: leave the buffer alone, or keep its inflation adaption at a user-defined annual rate funded from the other assets (skipped in months they cannot cover it). |
| FR20 | Altersvorsorgedepot: a locked, subsidised pension depot with yearly Grundzulage, Kinderzulage and one-time bonus, an optional § 10a tax refund, the legal contribution maximum, and a payout plan either in monthly instalments only or with a one-time payment of up to 30% plus smaller instalments. Net payouts offset the withdrawal need and any surplus is credited to the other assets. |
| FR21 | The web UI offers a section rail that brings each input panel, the chart and the table into view, and keeps every action and section reachable at any window width. The chart follows the active color scheme, including live toggles and OS changes under `auto`. |
| FR22 | Optional lower and upper bounds on the annual gain of ETF, bAV, Cash and Altersvorsorgedepot assets, on the pension adjustment and on the average inflation rate. The chart then shows the worst to best case of the total as a shaded area behind the lines, with the values in the tooltip and, for the end age, in the summary. Bounds are saved, loaded and reset with the other inputs. |
| FR23 | An Altersvorsorgedepot can keep taking contributions between an early retirement and its payout start. They are raised from ETF and regular Cash assets only, taxed like any sale, after living costs, buffer top-up, purchases and loan payments, and never by borrowing. Off by default. |
| FR24 | The web UI shows a short disclaimer (information only, no financial, tax or legal advice, no guarantee, use at own risk) next to the forecast without a click or a confirmation, and a longer version in the About window, in the active language. |

---

## 11. Acceptance criteria

| # | Criterion |
|---|---|
| AC1 | Forecast covers every month from current to end age inclusive, with per-asset and total values per row. |
| AC2 | Contributions applied in order (contribution then growth) for all pre-retirement months; stop at retirement (unless AC33 applies). |
| AC3 | Withdrawals begin at the retirement month; individual asset balances floor at zero, and any unmet need accrues as debt that drives total wealth negative and compounds at the debt interest rate, but never below the Privatinsolvenz floor. |
| AC12 | Total wealth, excluding any outstanding investment loan, never drops below `-PRIVATINSOLVENZ_SCHWELLE_EURO`; a forecast can enter the floor, escape via a later inheritance that repays the capped debt, and re-enter it, staying pinned at the floor whenever no rescue follows. |
| AC4 | ETF withdrawal tax matches §7.5 (allowance before tax); net cashflow reflects the deduction. |
| AC5 | Gross withdrawal is computed so net cashflow equals the user's net target (subject to available balance). |
| AC6 | Cost basis updates correctly on contribution and proportionally on withdrawal. |
| AC7 | Type-default gain rate used where no override is given; overrides take precedence. |
| AC8 | Retirement withdrawals inflated from today's currency before gross-up and allocation. |
| AC9 | bAV transfer allocates net balance to ETF/Cash with full-gains tax; bAV income pays monthly gains (no reinvestment) from the bAV retirement age, compounding before it. |
| AC10 | State pension start age validated to 63–67; configured tax rate and early-retirement penalty applied by the engine. |
| AC11 | State pension reflects earned growth until retirement and compounds the annual pension adjustment (*Rentenanpassung p.a.*) over forecast time, independently of price inflation; when the adjustment rate is below inflation, the pension loses real value against the inflation-indexed withdrawal target. |
| AC12 | UI shows read-only computed monthly growth per working year, an estimated early-retirement penalty, and net pension at start. |
| AC13 | Deactivating an asset excludes it from contributions/allocation/transfers while preserving its row and persisted config; reactivation restores it. |
| AC14 | No withdrawals from a bAV before its bAV retirement age; allocation ignores bAV until withdrawable. |
| AC15 | Inheritance below the Freibetrag is tax-free; above it the correct flat bracket rate by class applies; inactive inheritance is not injected. |
| AC16 | Saving a named profile persists the current snapshot and lists it; loading it restores the inputs and re-runs; deleting it removes it. Profile names are slugified (rejecting empty names and neutralizing path traversal), and the local backend round-trips the stored state. |
| AC17 | A VBLklassik asset reduces the post-retirement withdrawal target by its net (income-taxed) monthly pension from `vbl_start_age` onward, stays nominal under inflation, accrues one point per working year when "still in public service" is set, and produces no balance column; points convert to euros at `VBL_RENTE_PRO_PUNKT_EURO`. |
| AC18 | The navbar offers an English/German toggle; English is the default with no cache. `i18n.translate` returns the language-specific string, falling back to English and then to the raw key for missing entries. Selecting a language persists it to the cache (`language` key) and reloads; an unchanged selection is a no-op. |
| AC19 | A configured contribution adaption steps the monthly contribution at each anniversary of the forecast start (for an Altersvorsorgedepot one month later, with its contribution year) and nowhere in between; a rate of 0% leaves contributions flat; a negative rate shrinks them without ever producing a negative contribution; rates at or below −100% are rejected by the engine and clamped by the UI. |
| AC20 | A one-time investment reduces the assets by its amount in exactly the month of `investment_age` and in no other month, borrowing anything the assets cannot cover. A financed investment lowers total wealth by the loan when taken on, transfers each payment from assets to loan (leaving the total unchanged apart from interest), stops when the loan is repaid, and continues across the retirement boundary. Inactive investments are ignored, and investments produce no value column. |
| AC21 | A Notgroschen keeps its balance through retirement withdrawals (the need becomes debt once the other assets are exhausted), is refused as a bAV transfer target, still accepts pre-retirement contributions, stays flat while its retirement adaption is switched off (even with a rate configured), grows at exactly the configured rate once it is switched on and the other assets fund it, and is left untouched in months they cannot. |
| AC22 | The Notgroschen top-up is drawn from the other assets on top of the withdrawal, but is reported as a transfer: `net_cashflow` shows only the month's withdrawal, while any capital-gains tax the draw triggered is counted in `taxes`. |
| AC23 | A positive average annual salary increase raises the accrued state pension over the working years (and a negative one lowers it), progressively rather than in one jump, with the same formula behind the engine and the read-only UI estimate. |
| AC24 | The allowance is 0 at 119 EUR, 60 EUR at 120 EUR, 180 EUR at 360 EUR and 540 EUR from 1,800 EUR of own contributions a year; the child allowance ends with the Kindergeld; the bonus is paid once; 1,800 EUR at a 42% rate plus Soli refunds 497 EUR. |
| AC25 | With either payout option the depot is at exactly zero when the user reaches the plan end age, for positive, zero and negative gain rates; before that, nothing but its own payout plan reduces it. |
| AC26 | Without growth, every monthly change in total wealth equals `net_cashflow + depot_subsidy − taxes`, so no contribution, allowance or payout of an Altersvorsorgedepot is lost or counted twice. |
| AC27 | Saved states and profiles from before the Altersvorsorgedepot load with unchanged assets and unchanged results. |
| AC28 | Clicking a rail link scrolls only the frame holding its section and marks the link; at 1280px, 900px and 390px every top-bar action is visible and every section reachable through the menu button. The chart's colors equal the active scheme's tokens after a toggle, an OS change under `auto` and a change of the series count. The page requests nothing from an external host. |
| AC29 | For one ETF without taxes or withdrawals, gain bounds of 4% and 8% give edges that match compound interest at 4% and 8%. The unfavourable case combines the lowest gains, the lowest pension adjustment and the highest inflation; the forecast lies inside the range in every month of 150 random plans; a one-sided bound leaves the other edge on the forecast. |
| AC30 | With bounds set, the forecast frame, the table and every line keep their values and colors. The area has the color of the total line in both schemes, lies behind the lines, disappears and returns with the legend entry "total" (also across a scheme change and a forecast update), and works on the log axis and with a negative total. |
| AC31 | States and profiles saved before the bounds existed load with no bounds and unchanged results. A rate outside its bounds is refused with a message that names it. |
| AC32 | With contributions after retirement switched off, or without a retirement before the payout start, every result equals the one without the feature. Saved rows without the field, or with an invalid value, load as off. |
| AC33 | Switched on, contributions end at the payout start; each raises the depot by exactly the net sale proceeds, leaves bAV and Notgroschen untouched, is reduced to what ETF and Cash cover, and is skipped while there is debt. A contribution year that spans the retirement gets one full settlement. |
| AC34 | The net one-time payment is in the ETF assets in the first payout month and earns that month's gain, before and in retirement, with one or several ETFs and with empty ones; debt is repaid first. |
| AC35 | At 1600px and 390px the notice is visible in the results column, and it changes with the language toggle. The About window holds the long text in both languages. |

Each criterion is exercised by the test suite under [`tests/finev/`](../tests/finev/)
(notably `test_forecast.py`, `test_forecast_golden.py`, `test_validation.py`,
`test_config.py`, `test_pension.py`, `test_ui_*.py`). `test_e2e.py` adds
end-to-end coverage of the two runnable entry points — it launches
`python -m finev.cli` (as `mise run run`) and `python -m finev.app` (as
`mise run app`) as real subprocesses and asserts the CLI prints the forecast and
the app server boots and serves the page (run on demand via `mise run test-e2e`).
`test_ui_browser.py` drives the running page in headless Chromium for AC28 and AC30; it is
skipped where the browser is not installed (`mise run install-browsers`), which
includes CI.

---

## 12. Extensibility and design constraints

- **Engine/UI separation:** presentation modules must contain no domain math;
  business logic stays in `forecast`/`config`/`pension`/`altersvorsorge`.
- **Per-month hook points:** new monthly adjustments are added as pipeline steps
  in `forecast_wealth`, not as edits to a monolithic loop.
- **Asset types:** adding a type means adding handling to the relevant step
  functions (and UI rows), not branching everywhere.
- **Pluggable tax rules:** ETF, DRV, and Erbschaftsteuer parameters are
  config-driven and replaceable; alternative regimes are a config/dataclass swap.
- **Typed models at the boundary:** inputs/outputs are explicit frozen dataclasses
  and enums; illegal states (e.g. unknown strategy/relationship) are rejected at
  validation time.

---

## 13. Quality gates

Reproducible via `mise` tasks (the same gates CI runs): `format-check`, `lint`
(Ruff), `typecheck` (mypy, strict-ish), `test` (pytest), and `coverage`
(minimum **58%**). `mise run check` runs them together. See
[CLAUDE.md](../CLAUDE.md) for the pre-commit and PR workflow.

---

## 14. Versioning and releases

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
