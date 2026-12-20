# Forecast basics

## Purpose

User profile, assets in general, horizon, growth, asset activation, input validation and
the output columns.

## Inputs and defaults

### User profile (`UserProfile`)

| Field | Default | Notes |
|---|---|---|
| Current age (years) | — (30 in UI) | Required; whole years. |
| Current age (months) | 0 | 0–11; fractional start offset. |
| Retirement age | 67 | Contributions stop (an Altersvorsorgedepot can be the exception, [altersvorsorgedepot.md](altersvorsorgedepot.md#rules)) / withdrawals begin. |
| End age | 100 | Must be ≥ retirement age and > current age. |
| Currency | `EUR` | Display label only; no FX. |
| Average inflation rate | 2% (UI) / 0.02 (model) | Annual; inflates withdrawal targets. Must be > −100%. |
| Lower / upper bound of the inflation rate | none | Optional, each on its own. Must enclose the rate and be > −100% ([uncertainty.md](uncertainty.md#rules)). |
| Debt interest rate | 8% (UI) / 0.08 (model) | Annual rate charged on negative total wealth (debt); compounds monthly. Must be ≥ 0. |

### Assets (`Asset`)

Each asset row carries a name, a type (`ETF`, `bAV`, `Cash`, `Inheritance`,
`VBLklassik`, `Investment`, `Altersvorsorgedepot`, `Part-time income`), a current value,
an optional annual gain-rate override, a monthly contribution, an annual **contribution
adaption** (`monthly_contribution_growth_rate`,
[contributions.md](contributions.md#rules)), and an `active` toggle. ETF/Cash/bAV also
carry *unrealized gains* in the UI, which is converted to an `initial_cost_basis =
current_value − unrealized_gains`.

The extra fields of each asset type are in the specs for
[Notgroschen](notgroschen.md#inputs-and-defaults), [bAV](bav.md#inputs-and-defaults),
[VBLklassik](vblklassik.md#inputs-and-defaults),
[inheritance](inheritance.md#inputs-and-defaults),
[investments](investments.md#inputs-and-defaults),
[part-time income](part-time-income.md#inputs-and-defaults) and
[Altersvorsorgedepot](altersvorsorgedepot.md#inputs-and-defaults). The bounds on the
gain rate are in [uncertainty.md](uncertainty.md#inputs-and-defaults).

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
| Part-time income | 0.0% (no running balance; income) |

Defaults are configurable per-asset in the UI; the type default is used when no
override is given.

## Rules

### Horizon and timeline

Ages are tracked in months. The forecast runs from `start_age_months`
(`current_age_years × 12 + current_age_months`) through `end_age × 12` inclusive.
Month 0 is the seeded starting state (no cashflow applied); month ≥ 1 runs the
full pipeline. A fractional current age shifts the month-in-year of every row.

### Monthly growth rate

`monthly_rate = (1 + annual_rate)^(1/12) − 1`, applied **after** the month's
cashflow events so a contribution earns growth in the same month.

### Asset activation toggle

Deactivating an asset (`active = false`) excludes it from contributions,
withdrawal allocation, transfers, and as a transfer/inheritance target — it is
treated as a zero balance — while its row and configuration remain in the UI and
persisted cache, so it can be re-activated to compare scenarios.

### Outputs

`forecast_wealth()` returns a pandas `DataFrame`, one row per month, with columns:

| Column | Description |
|---|---|
| `month_index` | 0-based month from forecast start. |
| `age_years`, `age_months` | User age at that row. |
| `net_cashflow` | Net received (−)/contributed (+) that month, after taxes. Of the payouts of an Altersvorsorgedepot only the part spent on the withdrawal need appears, since the rest moves between the user's own assets. Of a part-time income in retirement only the part beyond the living costs appears ([part-time-income.md](part-time-income.md#rules)). |
| `taxes` | Total tax deducted that month (ETF + bAV + inheritance + Altersvorsorgedepot payouts). VBL/state pension tax is reflected via the reduced net withdrawal, not this column. |
| `depot_subsidy` | Allowances and tax refund of an Altersvorsorgedepot in the month they are credited ([altersvorsorgedepot.md](altersvorsorgedepot.md#rules)). Only present while such a depot is active, so other scenarios keep their columns. |
| *per-asset* | Balance for each balance-holding asset (column = asset name); inheritance, VBLklassik, investments and part-time income hold no balance and have no column. |
| `total` | Sum of all balance-holding asset balances, minus any outstanding debt and any unpaid investment loan ([investments.md](investments.md#rules)). The debt part is floored at the Privatinsolvenz threshold ([debt.md](debt.md#rules)); a running investment loan can take the reported total below it. |

The range of the total ([uncertainty.md](uncertainty.md#rules)) is a separate frame with
the columns `lower` and `upper`, one row per month. It feeds the chart and the summary
line only. The table, the CSV export and the CLI show the forecast alone.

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

## Requirements

- **FCST-01** Monthly forecast of each asset balance and the portfolio total from
  current age to end age, using type-default gain rates where no override is given.
- **FCST-02** Configurable default gain rates with per-asset overrides.
- **FCST-03** Per-asset activation toggle for what-if scenarios; deactivated assets
  excluded from calculations but preserved and persisted.
- **FCST-04** Inputs validated at the boundary (`forecast.py` validators, `config.py` on
  load, `ui_state` coercion); invalid inputs fail loudly.
- **FCST-05** Forecast covers every month from current to end age inclusive, with
  per-asset and total values per row.
- **FCST-06** Type-default gain rate used where no override is given; overrides take
  precedence.
- **FCST-07** Deactivating an asset excludes it from contributions/allocation/transfers
  while preserving its row and persisted config; reactivation restores it.
