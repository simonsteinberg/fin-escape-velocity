# Notgroschen (protected emergency buffer)

## Purpose

A Cash asset can be marked as a **Notgroschen**: the safety buffer a user keeps
so a long bear market can be ridden out by spending cash instead of selling ETFs
at a loss. The forecast models the *existence and upkeep* of that buffer, not
the bear-market strategy itself — no withdrawal is ever rerouted to it, and no
extra ETF return is assumed from having it.

## Inputs and defaults

**Cash-specific fields:** `notgroschen` (marks the account as a protected
emergency buffer), `notgroschen_keep_inflation` (whether that buffer keeps its
inflation adaption once contributions stop) and `notgroschen_inflation_rate`
(the annual rate used when it does). See [Rules](#rules).

## Rules

- **Never withdrawn from.** A Notgroschen is excluded from `_withdrawable_indices`, so
  neither the retirement withdrawal ([withdrawals.md](withdrawals.md#rules)) nor an
  investment payment ([investments.md](investments.md#rules)) can touch it. A need it
  could have covered is borrowed instead, so the buffer stays intact even while debt
  accrues.
- **Not an allocation target.** It is excluded from the Cash target pool, so bAV
  transfers, pre-retirement pension income and inheritance proceeds go to other
  ETF/Cash assets — money routed into the buffer could never come out again. A
  bAV transfer with `bav_transfer_etf_ratio < 1` therefore still requires a
  regular Cash asset and fails loudly without one.
- **Pre-retirement** it behaves like any Cash asset: it takes its monthly
  contribution and adaption ([contributions.md](contributions.md#rules)).
- **In retirement** contributions stop, and the user picks one of two
  behaviours with `notgroschen_keep_inflation`. Unset (the default), the buffer
  is simply left alone: nominal, so it slowly loses real value. Set, with a
  positive `notgroschen_inflation_rate`, `_apply_notgroschen_topup` moves enough
  from the other assets
  each month that the buffer ends the month at
  `balance × (1 + monthly rate)` after its own growth — i.e. the top-up is
  `balance × ((1 + monthly_rate) / (1 + monthly_gain_rate) − 1)`, floored at
  zero, so a buffer already out-earning the requested rate needs nothing. The
  top-up is **discretionary**: it is made in full or, in any month the remaining
  withdrawable assets cannot cover it after the tax on their sale, skipped. It
  therefore never borrows. It comes
  after the monthly repayment of debt from ETF and Cash ([debt.md](debt.md#rules)),
  which never uses the buffer.
- **Accounting.** The top-up is an *extra* draw on top of the month's
  withdrawal, so keeping the buffer level really does cost capital and can
  trigger ETF capital-gains tax. It is not spending, though: the money moves
  between the user's own assets, so `net_cashflow` reports the withdrawal alone
  and only the tax the draw incurred lands in `taxes` (the same split
  the [bAV transfer](bav.md#rules) uses).

## Requirements

- **NOTG-01** A Cash asset can be marked as a Notgroschen: never withdrawn from, never
  an allocation target, and contributed to normally before retirement. A second toggle
  chooses what happens in retirement: leave the buffer alone, or keep its inflation
  adaption at a user-defined annual rate funded from the other assets (skipped in months
  they cannot cover it after tax).
- **NOTG-02** A Notgroschen keeps its balance through retirement withdrawals (the need
  becomes debt once the other assets are exhausted), is refused as a bAV transfer
  target, still accepts pre-retirement contributions, stays flat while its retirement
  adaption is switched off (even with a rate configured), grows at exactly the
  configured rate once it is switched on and the other assets fund it, and is left
  untouched in months they cannot.
- **NOTG-03** The Notgroschen top-up is drawn from the other assets on top of the
  withdrawal, but is reported as a transfer: `net_cashflow` shows only the month's
  withdrawal, while any capital-gains tax the draw triggered is counted in `taxes`.
