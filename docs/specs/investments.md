# Investments (planned purchases)

## Purpose

Planned purchases, paid at once or financed by a loan.

## Inputs and defaults

**Investment-specific fields:** `investment_kind` (`one_time`/`long_term`),
`investment_amount` (the purchase price, i.e. the loan principal when financed),
`investment_age` (the age at which the purchase happens), and — for `long_term` only —
`investment_interest_rate` (annual, on the outstanding loan) and
`investment_monthly_payment`. An investment holds **no running balance**: it is a
planned purchase, not a holding, so it has no balance column and takes no contributions.
What it costs is modelled ([Rules](#rules)); what it is worth afterwards is not.

## Rules

An `Investment` asset is something the user plans to buy, not something they
hold. Active investments with a positive amount are handled by
`_apply_investments` in **both** the pre- and post-retirement phase:

- **One-time** (`one_time`): in the month the user reaches `investment_age`, the full
  `investment_amount` is raised from the assets via `_draw_from_assets` — the same
  gross-up, proportional allocation and ETF capital-gains tax as a withdrawal — and any
  part the assets cannot cover is borrowed as debt, which ETF and Cash repay from the
  next month on ([debt.md](debt.md#rules)).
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

## Requirements

- **INV-01** Investment assets: a planned purchase at a configurable age, either paid in
  one go or financed by a loan at a configurable interest rate and fixed monthly
  repayment. Purchases and repayments are raised from the assets like a withdrawal (tax
  and borrowing included); outstanding loans reduce total wealth; unrepayable loan terms
  are rejected.
- **INV-02** A one-time investment reduces the assets by its amount in exactly the month
  of `investment_age` and in no other month, borrowing anything the assets cannot cover.
  A financed investment lowers total wealth by the loan when taken on, transfers each
  payment from assets to loan (leaving the total unchanged apart from interest), stops
  when the loan is repaid, and continues across the retirement boundary. Inactive
  investments are ignored, and investments produce no value column.

## Out of scope

**What is not modelled:** the value of the thing bought. Neither kind creates an
asset, appreciates, or depreciates — the forecast answers "what does this
purchase cost me?", not "what is my net worth including the house?".
