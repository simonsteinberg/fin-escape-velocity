# Requirements without a test

These requirements were written before `mise run spec-check` existed and no test
checks their main claim. **Do not add entries.** The list may only get shorter: a
new requirement needs a test in the same pull request, and an entry is removed
when its requirement gets a test.

## Requirements without a test

- **TAX-03** Cost basis after a contribution and after a withdrawal. Only the
  golden hashes in `test_forecast_golden.py` notice a change.
- **BAV-03** No withdrawal from a bAV before its retirement age.
- **PENS-04** The read-only pension figures on the page. Only the functions that
  compute them are tested.

## Partly tested

The main claim of these requirements has a marked test, but the part named here has
not. `mise run spec-check` does not enforce this section, so keep it current by hand.

- TAX-01: the yearly reset of the allowance. Only tests that compare whole results
  with stored values notice a change.
- BAV-01: a retirement age other than 67. For the transfer, only a stored result
  notices a change. For the monthly gains, nothing does.
- INH-01: ETF before Cash when both exist.
- FCST-01: the total of several assets. Only tests of other areas notice a change.
- AVD-06: named profiles and unchanged results. Only saved rows are tested.
- UI-02: scrolling to a section, narrow windows and the colors of the chart. Only
  browser tests check them, and CI skips those.
- UI-05: everything except the requests to external hosts. Only browser tests check
  it, and CI skips those.
- UI-06: that the notice is visible at both widths and follows the language toggle.
  Only a browser test checks it, and CI skips it.
- RANGE-03: the color of the area in both schemes and the legend entry. Only browser
  tests check them, and CI skips those.
