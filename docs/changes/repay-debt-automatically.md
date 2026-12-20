# Repay old debt automatically

Status: approved.

## Why

Overdraft debt was repaid only by money handed to the user, such as an inheritance.
Debt from an earlier month was never repaid from savings. A plan could therefore pay
debt interest for decades next to a large ETF, which few people would do.

> A purchase costs 12,000 EUR, the assets cover 11,000 EUR and 500 EUR a month are
> saved. Before: the 1,000 EUR of debt grow with interest until the end of the plan.
> After: the next contributions repay them.

## Requirements added, changed or removed

- Added: DEBT-04 (monthly repayment from ETF and regular Cash), DEBT-05 (what is
  never used, and investment loans), DEBT-06 (taxes and bookkeeping), DEBT-07 (no
  residue, and no change without debt)
- Changed: DEBT-01 (debt is also repaid from savings)
- Removed: none

## Decisions and rejected alternatives

Every month, after the living costs, outstanding debt is repaid from the active ETF
and regular Cash assets as far as they go. This is always on.

- **Trade-off.** Selling the ETF costs tax now and gives up gains if the ETF earns
  more than the debt costs. In return the plan stops paying interest, and the rule is
  easy to explain.
- **Rejected: a switch.** It is one more input, and carrying debt next to savings is
  rarely wanted.
- **Rejected: repay only when the debt rate is above the gain rate.** It is harder to
  explain, and the gain is uncertain while the debt interest is not.
- **Order.** The repayment comes before the Notgroschen top-up and before purchases,
  because debt is expensive and the top-up is voluntary. Debt caused by a purchase is
  therefore repaid from the following month on.
- **Protected money.** A bAV, a Notgroschen and an Altersvorsorgedepot are never sold
  for a repayment. Investment loans keep their own repayment plan.

Existing forecasts with debt show other numbers. Forecasts without debt do not change.

## Open questions

None.

## Tasks

- [x] Update the area specs and the engine steps in `ARCHITECTURE.md`
- [x] Write the failing tests for DEBT-04 to DEBT-07
- [x] Add the repayment step to the engine
- [x] Update the hint on the depot row in both languages
- [x] Add the changelog entry
