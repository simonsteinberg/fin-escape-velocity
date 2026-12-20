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
- **Income:** from the `bav_retirement_age`, pay out the bAV's monthly gains as
  income, taxed at the full effective rate; the principal is **frozen** (does not
  compound) in payout months. Before that age, it compounds normally.

The full effective rate is defined in
[etf-and-tax.md](etf-and-tax.md#inputs-and-defaults).

## Requirements

- **BAV-01** bAV transfer at a configurable single retirement age (+ ETF ratio) and bAV
  monthly-gains income; bAV gains fully taxed at 26.25%.
- **BAV-02** bAV transfer allocates net balance to ETF/Cash with full-gains tax; bAV
  income pays monthly gains (no reinvestment) from the bAV retirement age, compounding
  before it.
- **BAV-03** No withdrawals from a bAV before its bAV retirement age; allocation ignores
  bAV until withdrawable.
