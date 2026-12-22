# VBLklassik pension

## Purpose

The VBLklassik occupational pension of the public sector.

## Inputs and defaults

**VBLklassik-specific fields:** `vbl_monthly_pension` (gross monthly pension at the
start age, today's euros), `vbl_monthly_growth_per_working_year` (extra gross monthly
pension per additional public-service working year — one Versorgungspunkt per year, i.e.
`VBL_RENTE_PRO_PUNKT_EURO`), and `vbl_start_age`. VBLklassik
holds **no running balance**: like inheritance it has no balance column and takes no
contributions; instead it pays a lifelong annuity that offsets withdrawals
([Rules](#rules)). In the UI the user enters either Versorgungspunkte (×
`VBL_RENTE_PRO_PUNKT_EURO`) or a direct euro amount, and a "still in public service"
checkbox toggles the per-working-year accrual.

**VBLklassik** — `VBL_RENTE_PRO_PUNKT_EURO` (gross monthly pension per
Versorgungspunkt, currently **€4.00**).

## Rules

For each active VBLklassik asset, from its `vbl_start_age` onward:

```
working_years = (min(age, retirement) − current) / 12   (accrued so far, as in state-pension.md)
gross(month)  = vbl_monthly_pension + working_years × vbl_monthly_growth_per_working_year
```

The whole pension is taxable income of its year ([income-tax.md](income-tax.md#use-in-the-forecast)), although by law the part
from taxed contributions is taxed less ([income-tax.md](income-tax.md#rules)). It also counts
for the health and care insurance, with the allowance for occupational pensions. From
retirement onward the combined gross VBL pension across all active VBLklassik assets
pays for the withdrawal, the tax and the insurance
([withdrawals.md](withdrawals.md#rules) step 3); for any
months where a VBL pension starts before retirement, what tax and contributions leave of it
is instead invested while still working ([contributions.md](contributions.md#rules)). Unlike the state
pension, the VBL pension is **not inflation-compensated** — it stays nominal at its
today's-euro value, so its real value erodes against the inflation-indexed withdrawal
target — and **no early-retirement reduction** is applied. The per-working-year growth
models the "still in public service" option as one Versorgungspunkt earned per working
year.

## Requirements

- **VBL-01** VBLklassik occupational pension as a lifelong, income-taxed annuity from a
  configurable start age that offsets withdrawals; entered as Versorgungspunkte (×
  `VBL_RENTE_PRO_PUNKT_EURO`) or a direct euro amount, with an optional "still in public
  service" accrual of one point per working year. The VBL pension is not
  inflation-compensated and holds no balance column.
- **VBL-02** A VBLklassik asset pays its gross, fully taxable monthly pension towards
  the need in retirement from `vbl_start_age` onward, stays nominal under
  inflation, accrues one point per working year when "still in public service" is set,
  and produces no balance column; points convert to euros at `VBL_RENTE_PRO_PUNKT_EURO`.
