# "When can I retire?"

Status: approved.

## Why

The app shows what happens for one retirement age and one withdrawal. Users who want to
know how early they can retire, or how much they can spend, have to try values by hand
and look for the first month with debt.

> Savings of 48,000 EUR without growth pay 1,000 EUR a month from 60 to 64. The app now
> says "60", and "1,920 EUR" for someone who retires at 62.

## Requirements added, changed or removed

- Added: RET-01 (earliest age), RET-02 (highest withdrawal), RET-03 (what counts as
  borrowing), RET-04 (gaps between working values), RET-05 (worst and best case), RET-06
  (other inputs), RET-07 (texts and layout), RET-08 (background search)
- Changed: none
- Removed: none

## Decisions and rejected alternatives

- **The rule is about borrowing for living costs, not about the total.** A total above
  zero can hide months of borrowing, and a total below zero can come from a purchase.
  The engine therefore counts what it borrows for withdrawals. Its results do not change.
- **Every age is tried from today on.** A bisection is faster, but misses the earliest
  age when a later one fails. This happens in rare plans with a Notgroschen. The page
  then names the first later age that fails.
- **Withdrawals are tried in steps of 10 EUR.** The search starts from a plan that can
  pay at least as much and goes down. It needs more forecasts than a bisection, but finds
  the highest amount. The area spec names the one assumption behind it.
- **The search runs in the background, in small steps on the server's event loop.** It
  takes up to several seconds, too long to wait for with every edit. A button was rejected,
  because the answers would be missing until someone looks for them. A thread or a process
  was rejected: a thread competes for the same interpreter lock, and a process has to
  receive all inputs and cannot be stopped as easily. The trade-off is that one step can
  delay another event by one forecast, about 10 ms.
- **The range uses the cases of the total's range.** `uncertainty.py` now hands them out,
  so both can never differ.

## Open questions

None.

## Tasks

- [x] Write the area spec and update the documents it touches
- [x] Count the borrowing for living costs in the engine
- [x] Write the search and its tests, including a comparison with trying everything
- [x] Show the answers above the chart, with texts in both languages
- [x] Measure the search and its effect on an edit
- [x] Add the changelog entry
