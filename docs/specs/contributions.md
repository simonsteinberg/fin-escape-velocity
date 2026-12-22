# Contributions

## Purpose

Monthly contributions before retirement and their annual adaption.

## Rules

Each active, non-inheritance asset receives its monthly contribution, added to
both balance and cost basis; the sum is recorded as positive net cashflow. The
contributions to a bAV end earlier if its payout starts before retirement
([bav.md](bav.md#rules)).

**Contribution adaption ("Dynamik").** Each asset carries an optional annual
adaption rate (`monthly_contribution_growth_rate`, default 0 = flat) that
adjusts its monthly contribution — typically to keep a savings plan level in
real terms against inflation. The rate may be negative (a shrinking plan) but
must be greater than −100%. The payment for a month is

`monthly_contribution × (1 + rate)^years_elapsed`

where `years_elapsed` is the number of completed years since the forecast start,
so the payment is constant within a year and steps on each **anniversary of the
forecast start** (months 12, 24, …), the same birthday alignment the yearly
display uses. The adapted amount is **floored at zero**: a shrinking plan decays
towards nothing but a contribution never turns into a withdrawal. Contributions
only run pre-retirement, so this floor holds for every month in which the
user is not yet retired. The one exception is an Altersvorsorgedepot that keeps
taking contributions from the ETF and Cash assets after an early retirement
([altersvorsorgedepot.md](altersvorsorgedepot.md#rules)); the same floor applies there.

If the state pension's ([state-pension.md](state-pension.md#rules)) or a VBLklassik
pension's ([vblklassik.md](vblklassik.md#rules)) start age falls **before** retirement,
the user is still working yet already drawing that pension. In those gap months the
combined pension, less its additional tax and contributions ([income-tax.md](income-tax.md#use-in-the-forecast)), is
**invested** rather than dropped: it is added to both the balance and cost basis of a single
target asset. The gross pension is recorded as positive net cashflow.
The target is the active ETF with the **highest annual gain rate**, or — when no ETF
exists — the highest-rate active Cash asset; ties resolve to the lowest index and the
target is fixed for the whole run. With no ETF or regular Cash asset the pension only
repays debt. The rest cannot be invested, and the app warns
([withdrawals.md](withdrawals.md#surplus-income)). A
part-time income before retirement goes to the same target, and it is refused without
one ([part-time-income.md](part-time-income.md#rules)). From retirement onward the
pensions instead pay for the withdrawal, the tax and the insurance
([withdrawals.md](withdrawals.md#rules) step 3), and only what exceeds it is invested, so they are never counted twice.

## Requirements

- **CONT-01** Pre-retirement monthly contributions per asset, applied (contribution then
  growth) until the retirement month ([AVD-02](altersvorsorgedepot.md#requirements) and
  [BAV-08](bav.md#requirements) are the exceptions).
- **CONT-02** Per-asset annual contribution adaption (default 0%, may be negative,
  entered in 0.1% steps in the UI): the monthly contribution steps once per forecast
  year and is floored at zero, so a pre-retirement contribution is never negative.
- **CONT-03** Contributions applied in order (contribution then growth) for all
  pre-retirement months; stop at retirement (unless
  [AVD-08](altersvorsorgedepot.md#requirements) applies).
- **CONT-04** A configured contribution adaption steps the monthly contribution at each
  anniversary of the forecast start (for an Altersvorsorgedepot one month later, with
  its contribution year) and nowhere in between; a rate of 0% leaves contributions flat;
  a negative rate shrinks them without ever producing a negative contribution; rates at
  or below −100% are rejected by the engine and clamped by the UI.
