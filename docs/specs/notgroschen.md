# Notgroschen (protected emergency buffer)

## Purpose

A Cash asset can be marked as a **Notgroschen**: the safety buffer a user keeps
so a long bear market can be ridden out by spending cash instead of selling ETFs
at a loss. The forecast models the *existence and upkeep* of that buffer, not
the bear-market strategy itself — no withdrawal is ever rerouted to it, and no
extra ETF return is assumed from having it.

With a **buffer amount**, only that amount is protected. What the account
holds above it is spent like other Cash, and a shortfall after retirement
is refilled from the ETFs.

## Inputs and defaults

**Cash-specific fields:** `notgroschen` (marks the account as a protected
emergency buffer), `notgroschen_keep_inflation` (whether that buffer keeps its
inflation adaption once contributions stop), `notgroschen_inflation_rate`
(the annual rate used when it does) and `notgroschen_target` (the buffer
amount in EUR; 0, the default, means no amount and protects the whole
account). See [Rules](#rules).

## Rules

The first four rules apply without a buffer amount. With one,
[Buffer amount](#buffer-amount) replaces the first, third and fourth.

- **Never withdrawn from.** `_available_balance` counts nothing of a Notgroschen, so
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

### Buffer amount

- **Only the amount is protected.** The balance above the buffer amount counts
  as withdrawable Cash in every draw: withdrawals, purchases, loan payments,
  debt repayment and other transfers out of Cash. It takes part in the
  proportional allocation with that excess alone, so no draw takes the account
  below the amount.
- **Refill in retirement.** While the balance is below the amount, each month
  from retirement on moves money from the ETFs into the buffer: the monthly
  contribution of the last working month (after its adaption), but never more
  than the gap. Without a contribution nothing is refilled. A plan that starts
  in retirement has no working month and uses the entered contribution. The
  refill is made in full or, if the ETFs cannot cover it after tax, skipped, so it never
  borrows. It runs where the top-up runs and is accounted the same way.
- **Before retirement** the contributions fill the buffer. Nothing is moved
  from the ETFs.
- **Value of the amount.** It is a fixed euro amount. With
  `notgroschen_keep_inflation` set, it is in today's money and grows at
  `notgroschen_inflation_rate` from the forecast start, and the refill closes
  any gap this opens. The top-up of the fourth rule is not made.
- **Allocation target.** As without an amount, no inheritance, bAV transfer or
  pension income is paid into the account.

## Requirements

- **NOTG-01** A Cash asset can be marked as a Notgroschen: never withdrawn from (with a
  buffer amount: only above it, NOTG-04), never an allocation target, and contributed
  to normally before retirement. A second toggle
  chooses what happens in retirement: leave the buffer alone, or keep its inflation
  adaption at a user-defined annual rate funded from the other assets (skipped in months
  they cannot cover it after tax).
- **NOTG-02** A Notgroschen without a buffer amount keeps its balance through
  retirement withdrawals (the need
  becomes debt once the other assets are exhausted), is refused as a bAV transfer
  target, still accepts pre-retirement contributions, stays flat while its retirement
  adaption is switched off (even with a rate configured), grows at exactly the
  configured rate once it is switched on and the other assets fund it, and is left
  untouched in months they cannot.
- **NOTG-03** The Notgroschen top-up is drawn from the other assets on top of the
  withdrawal, but is reported as a transfer: `net_cashflow` shows only the month's
  withdrawal, while any capital-gains tax the draw triggered is counted in `taxes`.
- **NOTG-04** A Notgroschen with a buffer amount is withdrawn from only above
  that amount, by every kind of draw, and keeps at least the amount (or its own
  lower balance). Without an amount the whole account stays protected.
- **NOTG-05** From retirement on, a Notgroschen below its buffer amount receives
  the last working month's contribution from the ETFs each month, capped at the
  gap, as a transfer (only the tax lowers wealth). The month is skipped if the
  ETFs cannot cover it after tax.
- **NOTG-06** The buffer amount is a fixed euro amount, or, with the inflation
  adaption switched on, grows at the configured rate from the forecast start.

## Decisions

- **Refill at the savings rate, not at once:** a single large sale could fall
  into a bear market and use up the yearly tax allowance at once.
- **Spend proportionally, not the excess Cash first:** a buffer account
  is drawn like other Cash above its amount, so there is one allocation
  rule for all assets.
- **No partial refill:** a month the ETFs cannot cover in full is skipped,
  like the inflation top-up.
- **Refill from ETFs only:** moving other Cash or a bAV into the buffer was not
  asked for.
