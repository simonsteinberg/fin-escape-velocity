# Part-time income as an asset type

Status: approved.

## Why

The app knows pensions, but no income from work after the retirement age or next to a
pension. Users who want to include such income had to lower the withdrawal target by
hand, which applies to every month and not to a period.

> Living costs are 2,000 EUR a month. A part-time income of 500 EUR from 60 to 63 lowers
> the withdrawals to 1,500 EUR in these three years only.

## Requirements added, changed or removed

- Added: JOB-01 (payment period), JOB-02 (inflation), JOB-03 (use in retirement), JOB-04
  (use before retirement), JOB-05 (several incomes, inactive ones, no balance), JOB-06
  (bookkeeping), JOB-07 (validation), JOB-08 (web app and saved state)
- Changed: none
- Removed: none

## Decisions and rejected alternatives

- **Three inputs:** start age, end age and monthly income after taxes. The trade-off is
  that the user has to work out the tax, for example with a payslip.
- **Rejected: a separate tax rate.** It is one more input, and the tax depends on the
  other income, which the app does not know.
- **Rejected: an own annual raise.** The amount rises with the average inflation rate,
  like the withdrawal target, so it keeps its real value. That is easy to explain.
- **Order in retirement.** The income covers what the pensions leave open, and an
  Altersvorsorgedepot payout covers what the income leaves open. Both are credited if
  they exceed the need, so the order does not change the total.
- **No income is dropped.** A plan without an active ETF or regular Cash asset is
  refused, as for an Altersvorsorgedepot. This also refuses a plan in which the living
  costs would always use up the income, in return for one simple rule.
- **Simplifications.** No extra pension points and no effect on the tax refund of an
  Altersvorsorgedepot. The area spec names the direction of both errors.

Forecasts without this asset type do not change.

## Open questions

None.

## Tasks

- [x] Write the area spec and update the specs it touches
- [x] Write the failing tests for JOB-01 to JOB-08
- [x] Add the income to the engine
- [x] Add the row, its texts and its saved fields to the web app
- [x] Add the changelog entry
