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
relationship ([Inputs and defaults](#inputs-and-defaults)). In retirement, the **net**
proceeds first cover what the other income leaves open of that month's withdrawal target
([withdrawals.md](withdrawals.md#rules)). The rest, and before retirement all of it, is
surplus income ([withdrawals.md](withdrawals.md#surplus-income)): it repays debt and is
credited to ETF assets (or Cash if no ETF exists), increasing both balance and cost
basis. `net_cashflow` contains only this rest. Inheritance assets hold no running balance
and are excluded from output columns.

## Requirements

- **INH-01** Inheritance events at a configured age, taxed by Erbschaftsteuer
  class/Freibetrag; net proceeds beyond the month's withdrawal target credited to ETF
  (then Cash).
- **INH-02** Inheritance below the Freibetrag is tax-free; above it the correct flat
  bracket rate by class applies; inactive inheritance is not injected.
