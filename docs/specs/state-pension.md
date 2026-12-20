# State pension

## Purpose

The statutory state pension (DRV).

## Inputs and defaults

| Field | Required | Notes |
|---|---|---|
| Current monthly amount (today-value) | Yes | Gross monthly state pension if the user stopped working today. |
| Annual income | Yes (UI) | Drives the read-only pension-points estimate. |
| Monthly growth per working year | Derived | Extra gross monthly pension earned in the *first* additional working year. Computed in `pension.py` from annual income and DRV params; shown read-only. |
| Average annual salary increase | 0.5% (UI) / 0.005 (model) | Compounds the pension earned per working year, so later working years are worth more than earlier ones ([Rules](#rules)). May be negative; must be > −100%. |
| Start age | Yes | Must be **63–67** inclusive. |
| Annual pension adjustment (*Rentenanpassung p.a.*) | 1% (UI) / 0.01 (model) | Annual growth applied to the accrued pension over time, **independent of price inflation**. When below the inflation rate, the pension loses real value. Must be > −100%. |
| Lower / upper bound of the adjustment | Optional | Each on its own. Must enclose the rate and be > −100% ([uncertainty.md](uncertainty.md#rules)). |
| Tax rate | Optional | Defaults to `DRV_BRUTTO_RENTE_STEUERSATZ` when omitted; must be in `[0, 1)`. |

DRV parameters (from `config.json`): `DRV_RENTENABSCHLAG_PRO_JAHR` (early-retirement
penalty per year), `DRV_RENTE_PRO_RENTENPUNKT_EURO`,
`DRV_DURCHSCHNITTS_JAHRESENTGELT_EURO`, `DRV_MAXIMALE_RENTENPUNKTE_PRO_JAHR`,
`DRV_BRUTTO_RENTE_STEUERSATZ`.

The UI shows three read-only displays: the computed monthly growth per working
year, the estimated early-retirement penalty for the chosen start age, and the
estimated net pension at start. The penalty is shown separately but applied to
the gross pension by the engine (see [Rules](#rules)).

## Rules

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
(*Rentenanpassung p.a.*, default 1%) over the months since the forecast start — **not**
price inflation. The withdrawal target itself remains inflation-indexed
([withdrawals.md](withdrawals.md#rules)), so when the adjustment rate is below inflation
the pension's real value erodes over time.

`working_years` is the working time accrued **so far**, capped at retirement:
`(min(age, retirement) − current) / 12`. From retirement onward this equals the full
current→retirement window; when the pension starts **before** retirement it grows month
by month through the gap, so the pension is not credited with working years the user has
not yet worked. `tax_rate` defaults to `DRV_BRUTTO_RENTE_STEUERSATZ`. From retirement
onward the net amount reduces the withdrawal target
([withdrawals.md](withdrawals.md#rules) step 2); in any months where the pension starts
before retirement, the same net amount is instead invested while still working
([contributions.md](contributions.md#rules)). The display-only estimates in `pension.py`
mirror this for the UI but are computed independently.

## Requirements

- **PENS-01** State-pension stream starting at age 63–67, with earned growth compounded
  by a configurable average annual salary increase (default 0.5%), a configurable annual
  pension adjustment (*Rentenanpassung p.a.*, default 1%) applied independently of price
  inflation, early-retirement reduction, and configured tax rate; net pension offsets
  withdrawals.
- **PENS-02** State pension start age validated to 63–67; configured tax rate and
  early-retirement penalty applied by the engine.
- **PENS-03** State pension reflects earned growth until retirement and compounds the
  annual pension adjustment (*Rentenanpassung p.a.*) over forecast time, independently
  of price inflation; when the adjustment rate is below inflation, the pension loses
  real value against the inflation-indexed withdrawal target.
- **PENS-04** UI shows read-only computed monthly growth per working year, an estimated
  early-retirement penalty, and net pension at start.
- **PENS-05** A positive average annual salary increase raises the accrued state pension
  over the working years (and a negative one lowers it), progressively rather than in
  one jump, with the same formula behind the engine and the read-only UI estimate.
