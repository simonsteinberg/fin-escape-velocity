# bAV (occupational pension)

## Purpose

Transfer and payout of an occupational pension.

## Inputs and defaults

**bAV-specific fields:** `bav_strategy` (`transfer`/`income`),
`bav_retirement_age`, `bav_transfer_etf_ratio` (share to ETF; remainder to
Cash). The bAV retirement age is the transfer year for `transfer` and the payout
start age for `income`.

## Rules

- **Transfer:** across the 12 months of the `bav_retirement_age` year, transfer
  an equal monthly fraction (`1 / remaining_months`) of the bAV balance. The
  gains portion is taxed at the full effective rate (no Teilfreistellung), and the
  net transfer is split to ETF/Cash by `bav_transfer_etf_ratio`. A transfer
  requires at least one ETF target (if ratio > 0) and one Cash target (if ratio
  < 1).
- **Income:** from the `bav_retirement_age`, but not before retirement, pay out the
  bAV's monthly gains as income, taxed at the full effective rate; the principal is
  **frozen** (does not compound) in payout months. Until then, it compounds normally.
  The gain is that of the balance at the start of the month. The net payout covers the
  withdrawal target after the pensions, and the rest is surplus income
  ([withdrawals.md](withdrawals.md#surplus-income)). `net_cashflow` contains only the
  part that is invested or repays debt; the tax is in `taxes`.

The full effective rate is defined in
[etf-and-tax.md](etf-and-tax.md#inputs-and-defaults).

## Requirements

- **BAV-01** bAV transfer at a configurable single retirement age (+ ETF ratio) and bAV
  monthly-gains income; bAV gains fully taxed at 26.25%.
- **BAV-02** bAV transfer allocates net balance to ETF/Cash with full-gains tax; bAV
  income pays monthly gains (they do not stay in the bAV) from the bAV retirement age,
  compounding before it.
- **BAV-03** No withdrawals from a bAV before its bAV retirement age; allocation ignores
  bAV until withdrawable.
- **BAV-04** The net bAV income lowers the amount drawn from the assets in the same
  month, and what the withdrawal target does not need is surplus income (WDR-06). While
  assets are left, a positive gain rate therefore gives more wealth than one of 0%.
