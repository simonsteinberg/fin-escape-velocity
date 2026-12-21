# Calculator for income tax and social contributions

Status: approved.

## Why

The app asks for tax rates that most users do not know, and it deducts no health and care
insurance from pensions. This change adds the calculator. Later changes use it in the
forecast and remove the tax rate fields.

> A single person with 3,000 EUR gross a month keeps 2,066 EUR. The app can compute that,
> and also the gross pay behind 2,066 EUR net.

## Requirements added, changed or removed

- Added: INC-01 to INC-05 (tax), INC-06 to INC-09 (taxable income), INC-10 to INC-14
  (contributions), INC-15 (net and gross pay), INC-16 (index),
  INC-17 (relief for people above 64)
- Changed: none
- Removed: none

No forecast result and nothing in the web app changes.

## Decisions and rejected alternatives

- **Own functions instead of a library.** The rules are short and the repository keeps its
  tax values in `config.json`. The trade-off is that the values must be updated each year.
- **No rounding to whole euros.** The official result is up to 2 EUR a year lower. In return
  small changes have small effects, and net to gross has an exact answer.
- **One factor for all euro limits.** `index` scales the input down and the result up, which
  equals scaling every limit. Rejected: separate factors for tax and social insurance,
  because the forecast has only one inflation rate.
- **Net to gross returns the smallest gross pay that leaves at least the net.** Net pay
  jumps at the mini-job limit, so some amounts have no gross pay and others have two.
  Rejected: an error message, because the user cannot know these gaps.
- **A mini-job counts with pension contributions.** This is the rule without an opt-out. It
  costs the employee 3.6% and earns pension points.
- **The taxed share of a VBL pension is an argument.** It depends on the contributions of
  each person, so there is no value that fits everybody.
- **The relief for people above 64 takes the calendar year after the 64th birthday.** The law
  fixes percentage and maximum by it. Payouts taxed with the Ertragsanteil are a field of
  their own, because they get no relief. The trade-off is that the caller must split a VBL
  pension.

## Open questions

For the change that uses the calculator: the default for the untaxed share of a VBL
pension, and whether the limits grow with inflation or with wages.

## Tasks

- [x] Read and record the sources
- [x] Write the area spec and the failing tests for INC-01 to INC-17
- [x] Add the constants and their validation
- [x] Add the tax, contribution and net pay modules
- [x] Compare with the official calculator and the official tables
- [x] Add the changelog entry
