# Debt and Privatinsolvenz (negative total wealth)

## Purpose

What happens when the assets cannot cover the withdrawals.

## Inputs and defaults

**Privatinsolvenz** — `PRIVATINSOLVENZ_SCHWELLE_EURO` (currently **€100,000**, a
positive amount) is the most negative total wealth a forecast may reach. It is a
config-only constant (no UI control). See [Rules](#rules).

## Rules

When a month's withdrawal exceeds the available assets, the unmet net need is
booked as **debt** — a running, non-negative balance held in engine state. Total
wealth is the asset sum **minus** this debt, so it may go negative once assets
are exhausted. Each month any outstanding debt compounds by the monthly
equivalent of the profile's `debt_interest_rate` (`_apply_debt_interest`). Net
inheritance proceeds **repay** outstanding debt before the remainder is invested.
Debt is not a separate output column; it is reflected only in a reduced (possibly
negative) `total`.

**Privatinsolvenz floor.** As the last step of each month, the debt is capped so that
total wealth cannot fall below `-PRIVATINSOLVENZ_SCHWELLE_EURO`
([Inputs and defaults](#inputs-and-defaults)): `_apply_insolvency_floor` sets
`debt = min(debt, asset_total + floor)`. Because the cap is applied to the carried-over
state (not just the output row), a capped debt **stops compounding** — so it stays
pinned at the floor while insolvent, yet a later inheritance large enough to repay the
capped debt can lift the forecast back into the green. A forecast may therefore enter
Privatinsolvenz, escape via an inheritance, and re-enter it later; the total stays at
the floor for any span where no rescue follows, including permanently once none can.

## Requirements

- **DEBT-01** When withdrawals exhaust the assets, the unmet need is borrowed so total
  wealth can go negative; the debt compounds monthly at the configured annual debt
  interest rate and is repaid by net inheritance proceeds.
- **DEBT-02** Total wealth (excluding any outstanding investment loan, which is secured
  borrowing rather than an overdraft) is floored at the configured Privatinsolvenz
  threshold (`-PRIVATINSOLVENZ_SCHWELLE_EURO`); the capped debt stops compounding, so a
  later inheritance can repay it and lift the forecast back out of insolvency, and the
  total stays at the floor for any span without such a rescue.
- **DEBT-03** Total wealth, excluding any outstanding investment loan, never drops below
  `-PRIVATINSOLVENZ_SCHWELLE_EURO`; a forecast can enter the floor, escape via a later
  inheritance that repays the capped debt, and re-enter it, staying pinned at the floor
  whenever no rescue follows.
