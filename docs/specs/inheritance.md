# Inheritance

## Purpose

Inheritance events and Erbschaftsteuer.

## Inputs and defaults

**Inheritance-specific fields:** `inheritance_gross_amount`, `inheritance_age`
(year the event occurs), `inheritance_relationship` (heir class).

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

## Rules

At the configured `inheritance_age` (in the matching month), an active inheritance asset
with a positive gross amount triggers an event: Erbschaftsteuer is computed by
relationship ([Inputs and defaults](#inputs-and-defaults)). The **net** proceeds are a
one-time payment ([withdrawals.md](withdrawals.md#one-time-payments)), before and in
retirement: they do not pay the need of that month. They repay debt and are credited to ETF
assets (or Cash if no ETF exists), increasing both balance and cost basis. `net_cashflow`
contains the whole net proceeds, less what no asset can receive. Inheritance assets hold no
running balance and are excluded from output columns.

## Requirements

- **INH-01** Inheritance events at a configured age, taxed by Erbschaftsteuer
  class/Freibetrag; the whole net proceeds repay debt and are credited to ETF (then Cash),
  see WDR-10.
- **INH-02** Inheritance below the Freibetrag is tax-free; above it the correct flat
  bracket rate by class applies; inactive inheritance is not injected.
