# Notgroschen (protected emergency buffer)

## Purpose

A Cash asset can be marked as a **Notgroschen**: the safety buffer a user keeps
so a long bear market can be ridden out by spending cash instead of selling ETFs
at a loss. The forecast models the *existence and upkeep* of that buffer, not
the bear-market strategy itself: no withdrawal is ever rerouted to it, and no
extra ETF return is assumed from having it.

Exactly the entered **buffer amount** is protected. What the account holds above
it is spent like other Cash, and a shortfall after retirement is refilled from
the ETFs.

## Inputs and defaults

**Cash-specific fields:** `notgroschen` (marks the account as a protected
emergency buffer), `notgroschen_target` (the buffer amount in EUR, default 0,
which protects nothing), `notgroschen_keep_inflation` (whether the amount grows,
off by default) and `notgroschen_inflation_rate` (the annual rate at which it
then grows; 2% in the web app). The example scenario protects 15,000 EUR.

- **Emptied input.** An emptied buffer amount counts as 0.
- **Saved states and profiles** from before the buffer amount existed protected
  the whole account. A saved row without an amount therefore loads with its
  current balance as the amount. A saved 0 stays 0. Contributions and interest
  above the amount become spendable.

## Rules

- **Only the amount is protected.** The balance above the buffer amount counts
  as withdrawable Cash in every draw (`_available_balance`): withdrawals
  ([withdrawals.md](withdrawals.md#rules)), purchases and loan payments
  ([investments.md](investments.md#rules)), debt repayment
  ([debt.md](debt.md#rules)) and other transfers out of Cash. That excess is used
  before any ETF ([withdrawals.md](withdrawals.md#cash-before-etf)), and no draw takes the account
  below the amount. A need that the protected money could have covered is borrowed
  instead.
- **0 protects nothing.** The account is then drawn down like other Cash, with
  or without the inflation adaption.
- **Not an allocation target.** Whatever its amount, a Notgroschen is excluded
  from the Cash target pool, so bAV payouts, pre-retirement pension income and
  inheritance proceeds go to other ETF/Cash assets. Below the amount, that money
  could not come out again. A bAV payout without an ETF or a regular
  Cash asset is therefore reported as uninvested ([bav.md](bav.md#rules)).
- **Before retirement** it takes its monthly contribution and adaption like any
  Cash asset ([contributions.md](contributions.md#rules)). Nothing is moved from the
  ETFs.
- **Refill in retirement.** While the balance is below the amount, each month
  from retirement on moves money from the ETFs into the buffer
  (`_apply_notgroschen_topup`): the monthly
  contribution of the last working month (after its adaption), but never more
  than the gap. Without a contribution nothing is refilled. A plan that starts
  in retirement has no working month and uses the entered contribution. The
  refill is made in full or, if the ETFs cannot cover it after tax, skipped, so it never
  borrows. It comes after the monthly repayment of debt from ETF and Cash
  ([debt.md](debt.md#rules)).
- **Value of the amount.** It is a fixed euro amount. With
  `notgroschen_keep_inflation` set, it is in today's money and grows at
  `notgroschen_inflation_rate` from the forecast start, and the refill closes
  any gap this opens. The switch has no other effect.
- **Accounting.** The refill is an *extra* draw on top of the month's
  withdrawal and can trigger ETF capital-gains tax. It is not spending, though:
  the money moves between the user's own assets, so `net_cashflow` reports the
  withdrawal alone and only the tax the draw incurred lands in `taxes`.
- **Interest** is taxed like that of other Cash
  ([etf-and-tax.md](etf-and-tax.md#interest-on-cash)). The tax is smaller than the interest,
  so it never lowers the protected amount.

## Requirements

- **NOTG-01** A Cash asset can be marked as a Notgroschen with a buffer amount:
  withdrawn from only above that amount, never an allocation target, and
  contributed to normally before retirement.
- **NOTG-02** A Notgroschen that holds no more than its buffer amount keeps its
  balance through retirement withdrawals (the need becomes debt once the other
  assets are exhausted). A Notgroschen receives no bAV payout and
  still accepts pre-retirement contributions.
- **NOTG-03** The Notgroschen refill is drawn from the ETFs on top of the
  withdrawal, but is reported as a transfer: `net_cashflow` shows only the month's
  withdrawal, while any capital-gains tax the draw triggered is counted in `taxes`.
- **NOTG-04** A Notgroschen is withdrawn from only above
  its buffer amount, by every kind of draw, and keeps at least the amount (or its own
  lower balance).
- **NOTG-05** From retirement on, a Notgroschen below its buffer amount receives
  the last working month's contribution from the ETFs each month, capped at the
  gap, as a transfer (only the tax lowers wealth). The month is skipped if the
  ETFs cannot cover it after tax.
- **NOTG-06** The buffer amount is a fixed euro amount, or, with the inflation
  adaption switched on, grows at the configured rate from the forecast start.
- **NOTG-07** With a buffer amount of 0 nothing is protected: every draw treats
  the account like other Cash, with or without the inflation adaption.
- **NOTG-08** A saved Cash row marked as a Notgroschen without a buffer amount
  loads with its current balance as the amount, every other row with 0. A saved
  0 stays 0, and an emptied input counts as 0.

## Decisions

- **Refill at the savings rate, not at once:** a single large sale could fall
  into a bear market and use up the yearly tax allowance at once.
- **Excess Cash first:** above its amount, a buffer account is spent before the
  ETFs, like other Cash. This replaces the split by balance
  ([withdrawals.md](withdrawals.md#decisions)).
- **No partial refill:** a month the ETFs cannot cover in full is skipped.
- **Refill from ETFs only:** moving other Cash into the buffer was not asked for,
  and a bAV is locked.
- **Rejected: no amount (0 or empty) protects the whole account.** A user who
  enters 0 expects the cash to be spent, but the account only grew. The amount is
  therefore literal. Trade-off: contributions and interest above the amount are
  now spent, and protecting them needs a higher amount.
- **Saved rows get their balance as the amount, not 0:** 0 would silently drop
  the protection the user had chosen.
