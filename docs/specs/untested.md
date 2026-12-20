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
- **FCST-07** A deactivated asset takes no part in contributions, withdrawals and
  transfers, and comes back unchanged.
