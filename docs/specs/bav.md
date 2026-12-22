# bAV (occupational pension)

## Purpose

A bAV with a balance, contributions and a payout that is either monthly or all at once.

## Inputs and defaults

| Field | Default | Notes |
|---|---|---|
| `bav_strategy` | `lump_sum` | Payout: `monthly` (until the end age) or `lump_sum` (all at once). |
| `bav_retirement_age` | 67 | Age at which the payout starts. |
| `bav_payout_end_age` | 85 | Age at which a monthly payout has used up the balance. No effect with `lump_sum`. |

The balance, gain rate, contribution and its adaption are those of every asset with a
balance ([forecast.md](forecast.md#assets-asset)). There is no *unrealized gains* input,
because the whole payout is taxed.

## Rules

**Contributions** end at the payout start or at retirement, whichever comes first.

**Locked balance.** Nothing but its own payout ever takes money out of a bAV: no
withdrawal, purchase, loan payment, repayment of debt, Notgroschen refill or depot
contribution. Living costs that nothing else covers before the payout are borrowed
([debt.md](debt.md#rules)).

**Payout start.** The payout starts in the month of the bAV retirement age, also if the
user retires later.

- **Monthly:** the instalment is `remaining balance / remaining months`, set at the start
  and reviewed every twelve months. The rest keeps earning the gain rate. The last
  instalment, in the month before the end age, pays out everything that is left, so the
  balance is exactly zero at the end age. This is the plan of the Altersvorsorgedepot
  (`altersvorsorge.plan_instalment`).
- **All at once:** the whole balance is paid out in the first payout month.

**Tax and insurance.** The whole payout is taxable income of its year, not only its gains, as
for a bAV from untaxed contributions ([income-tax.md](income-tax.md#rules)). It is taxed with
all other income of that year, so a payout at once usually costs more tax. A payout at once
bears the additional tax that it causes. For the health and
care insurance a monthly payout counts in its month, and a payout at once with 1/120 in each
of the following 120 months ([income-tax.md](income-tax.md#use-in-the-forecast)). The tax is too high if contributions were made from
taxed income.

**Where the money goes.** In retirement a monthly gross payout covers the need of its month (withdrawal,
tax and insurance) after the state pension and VBLklassik and before a part-time income
([withdrawals.md](withdrawals.md#rules)). The rest, and before retirement everything
above tax and contributions, repays debt and then goes to the ETF assets by balance weight, or to the regular
Cash assets without an ETF. A payout at once does not pay the need: what its tax leaves goes
there directly ([withdrawals.md](withdrawals.md#one-time-payments)). Without an ETF and
regular Cash, a payout at once first pays the open need of its month. The forecast still
runs: the rest is paid to the user, leaves the total and is reported as `uninvested_income`
with the pop-up warning ([withdrawals.md](withdrawals.md#surplus-income)).

**Bookkeeping.** The payout comes out of the user's own balance, so moving it to another
asset is no cashflow. `net_cashflow` holds only the withdrawal and the part that no asset can
receive, as a negative amount. The tax is in `taxes`, the contributions in
`social_insurance`.

**The payout age has passed at the forecast start.** Month 0 is only the starting state,
so the payout starts in month 1:

- All at once pays the whole balance in month 1.
- Monthly continues with the months that are left until the end age.
- If the end age has been reached, too, no month is left. The whole balance is paid out
  at once in month 1. The asset row says so.

**Invalid ages.** With `monthly`, the end age must be greater than the bAV retirement age.
The engine refuses other values with a message that the page shows, and the scenario
sliders do not offer them.

**Several bAVs** run independently, each with its own option and ages.

**Saved data from version 0.11 and before** ([saved-state.md](saved-state.md#rules)):

| Saved | Loads as |
|---|---|
| `transfer` (moved to ETF and Cash within twelve months) | `lump_sum` |
| `income` (paid out the monthly gains only) | `monthly` |
| no end age | 85, or one year after the bAV retirement age (entered or scenario, the later one) if that is later |
| `bav_transfer_etf_ratio_pct` and its scenario value | dropped |

**Web app.** The payout stands under its own sub-heading with a help text on the plan,
the tax and the insurance. The end age is shown only for the monthly payout, and its
option names that age ("Monthly until 85").

Example without growth and inflation: single, childless, 67 in 2026, a state pension of 1,500
EUR a month and a bAV of 216,000 EUR. Paid out monthly until 85, that is 1,000 EUR a month
gross for 18 years. All at once, the 216,000 EUR are taxed in one year.

| | Monthly until 85 | All at once |
|---|---|---|
| Additional income tax | 35,685 EUR | 87,070 EUR |
| Additional contributions | 39,397 EUR | 42,719 EUR |
| Left of 216,000 EUR | 140,918 EUR | 86,211 EUR |

## Decisions

- **Only the two options that a contract offers.** Rejected: keeping the old strategies.
  They spread a one-time payment over a year, froze the balance forever and sold the
  capital like an ETF without any tax.
- **All at once is the default,** because it replaces the old default `transfer`. A row
  saved without an option therefore behaves like the other converted rows.
- **The two old strategies are converted, not refused.** Results change, but no plan
  has to be entered again.
- **An end age that has passed is no error.** It happens to a converted plan of an older
  user, and an error would block the whole forecast.
- **No ETF share.** Surplus money goes where all other surplus income goes, so there is
  one rule.
- **Surplus regular income from outside is credited before a monthly payout.** It only decides which money
  counts as uninvested, and only without an ETF and regular Cash.
- **Rejected: inputs for the tax rates.** The tax is calculated from the income of the
  year.

## Requirements

- **BAV-03** Nothing but its own payout takes money out of a bAV, before and after its
  retirement age. Living costs that nothing else covers before the payout are borrowed.
- **BAV-04** A monthly gross payout covers the need of its month (withdrawal, tax and
  insurance) after the state pension
  and VBLklassik and before a part-time income. The rest repays debt and is then invested
  (WDR-06). A payout at once does not pay the need (WDR-10, WDR-11). `net_cashflow` holds no payout, except as a loss the part that no asset can receive.
- **BAV-05** A monthly payout is the remaining balance divided by the remaining months,
  reviewed every twelve months, while the rest earns its gain rate. The balance is exactly
  zero at the end age, for positive, zero and negative gain rates, and with several bAVs.
- **BAV-06** All at once pays out the whole balance in the first payout month.
- **BAV-07** The whole payout is taxable income of its year, not only the gains. All at
  once is taxed in one year, bears the additional tax that it causes, and counts with 1/120 a month for the insurance.
- **BAV-08** The payout starts at the bAV retirement age, before or in retirement.
  Before retirement the payout less tax and contributions repays debt and is then invested. Contributions end at
  the payout start or at retirement, whichever comes first.
- **BAV-09** No balance stays locked when the payout age has passed at the forecast start:
  all at once pays in month 1, monthly continues with the remaining months, and a plan
  whose end age has been reached pays everything in month 1. The row says so. An end age
  at or below the bAV retirement age is refused for a monthly payout.
- **BAV-10** A saved bAV with `transfer` loads as all at once, one with `income` as monthly
  until 85 or later. All other fields stay, and the forecast runs for every saved age.
- **BAV-11** The bAV row shows only the fields of the chosen option. Its texts, in English
  and German, name the end age, that the payout is taxed with the other income of the
  year, and that a payout at once counts for the insurance for ten years.

BAV-01 and BAV-02 (transfer to ETF and Cash, monthly gains as income) are removed. See
BAV-05 to BAV-08.

## Out of scope

Lifelong pensions from a bAV and a mix of both options.
