# Withdrawals

## Purpose

The monthly withdrawal target in retirement and how the assets pay for it.

## Inputs and defaults

### Withdrawal plan (`WithdrawalPlan`)

- A single **net monthly withdrawal target**: the amount the user has left each month after
  income tax, ETF tax, and health and care insurance. The engine adds all of them.
- Allocation strategy: **Cash first**, then ETF ([Cash before ETF](#cash-before-etf)).
  (`CASH_FIRST` is the only valid value of the `AllocationStrategy` enum.)
- The target is specified in **today's currency** and inflated to each retirement
  month.
- An optional `StatePension` that pays for a part of the need each month.

## Rules

1. Inflate the base net target to the current month. A **one-time payment** of the month
   is credited before anything else (see [One-time payments](#one-time-payments)).
2. Add the **income tax** and the **contributions** of the month ([income-tax.md](income-tax.md#use-in-the-forecast)). The sum is the
   **need** of the month. Contributions can be due without any income: a voluntary member
   pays them from the assets.
3. Subtract the month's regular income before tax, in this order, until nothing is left to cover:
   1. the **state pension** and the **VBLklassik pension**
      ([vblklassik.md](vblklassik.md#rules)),
   2. the **monthly bAV payout** ([bav.md](bav.md#rules)),
   3. the **part-time income** ([part-time-income.md](part-time-income.md#rules)),
   4. the **monthly Altersvorsorgedepot payout**
      ([altersvorsorgedepot.md](altersvorsorgedepot.md#rules)).

   What is left over is **surplus income** (see below).
4. Determine **withdrawable** assets: ETF and Cash. (State and VBLklassik pensions and part-time income are
   not withdrawable balances; a Cash asset marked as a Notgroschen
   counts only above its buffer amount,
   [notgroschen.md](notgroschen.md#rules), and a bAV and an Altersvorsorgedepot pay
   out by their own plan only, [bav.md](bav.md#rules),
   [altersvorsorgedepot.md](altersvorsorgedepot.md#rules).)
5. Take the rest of the need from **Cash first**. **Gross up** only the part that the ETFs
   must pay, to cover the capital-gains tax on its taxable gains, accounting for any
   remaining annual allowance (`_gross_up_withdrawal`).
6. Within Cash and within the ETFs, split the amount by available balance, capped at the
   total available (each balance floors at 0).
7. Reduce each asset's cost basis proportionally to the fraction withdrawn.
8. Tax the ETF taxable gains beyond the remaining allowance at the effective
   rate; record taxes and net cashflow.
9. If the assets could not cover the rest of the need, the unmet remainder is
   **borrowed**: it is added to the running debt and recorded as net cashflow, so
   total wealth is allowed to go below zero. Debt left from earlier months is repaid
   after the withdrawal, from what ETF and Cash still hold (see
   [debt.md](debt.md#rules)).

### Cash before ETF

Every draw uses up the available Cash before it sells an ETF:

1. all active Cash by available balance: a regular Cash asset down to 0, a Notgroschen
   down to its buffer amount ([notgroschen.md](notgroschen.md#rules)),
2. then the active ETFs by balance weight,
3. what is still missing is borrowed, where the draw may borrow at all.

This holds for the need of a month, purchases and loan payments, the repayment of debt and
the depot contribution after retirement, before and in retirement. The Notgroschen refill
is the exception: it comes from the ETFs only. While Cash covers a draw, no ETF is sold, so
there is no tax on it and no allowance is used.

Example without growth, inflation, tax and insurance: living costs of 2,000 EUR, 3,000 EUR
of regular Cash, a Notgroschen of 15,500 EUR with a buffer amount of 15,000 EUR, and an ETF.
In month 1 Cash pays 2,000 EUR, in month 2 it pays the last 1,500 EUR and the ETF 500 EUR.
From month 3 on the ETF pays everything, and the 15,000 EUR stay.

### One-time payments

A one-time payment is an inheritance, a bAV paid out all at once (also a monthly one whose
end age has passed), or the one-time payment of an Altersvorsorgedepot. It does not pay the
need of its month. It first pays its own tax: the inheritance tax, or the additional income
tax that the payout causes ([income-tax.md](income-tax.md#use-in-the-forecast)). The rest
goes, before and in retirement:

1. to outstanding debt,
2. then to the active ETF assets by balance weight,
3. without an active ETF, to the active regular Cash assets by balance weight.

This happens before the need is drawn from the assets, so that month can already use the
money through the ETF or Cash asset. Several payments in one month are credited one after
the other: inheritances, bAVs, then the depot.

Without an active ETF or regular Cash asset, what is left after the debt pays the need that
the regular income leaves open. Otherwise the plan would borrow in a month with money at
hand. The rest is surplus income that cannot be invested (see below).

The health and care contributions on a payout at once are no part of it. They are due over
the ten years after it and belong to the need of those months.

Example without growth, inflation, tax and insurance: a target of 2,000 EUR, a pension of
1,500 EUR, an ETF, no Cash and an inheritance of 40,000 EUR. The 40,000 EUR go to the ETF, and 500 EUR are
then drawn from the ETF.

### Surplus income

Regular income that a month does not need for the withdrawal, the tax and the insurance is
never lost silently:

1. It repays outstanding debt ([debt.md](debt.md#rules)).
2. The rest goes to the active **ETF** assets by balance weight.
3. Without an active ETF, it goes to the active **Cash** assets by balance weight, but
   never to a Notgroschen.
4. Without either, it cannot be invested. The forecast still runs and leaves this money
   out of the wealth and of `net_cashflow`. A bAV
   payout comes out of the wealth, so there it is a negative `net_cashflow`. The column `uninvested_income`
   ([forecast.md](forecast.md#outputs)) holds the amount (if it is at least one cent
   over the whole plan), and the web app shows a
   **pop-up warning** that asks the user to create an ETF or Cash asset.

The warning appears when the problem starts, not again on every recalculation while it
lasts. Loading the page or switching the language starts over. It names the age from
which the income is missing. It looks at the entered values, not at the scenario.

Before retirement there is no withdrawal, so all income above its tax and contributions is
surplus. Pensions and
part-time income then go to a single asset ([contributions.md](contributions.md#rules)).

A part-time income or an Altersvorsorgedepot without an ETF or regular Cash asset is
still refused before the forecast runs, also with a pop-up message.

Example without growth, inflation, tax and insurance: a target of 2,000 EUR and pensions of
2,300 EUR. Every month 300 EUR go to the ETF. Without an ETF they go to Cash. Without
both, the warning appears and the wealth does not change.

## Decisions

- **Debt before the ETF.** Debt is repaid from ETF and Cash every month anyway, so
  investing first would only add the tax on the sale.
- **Warn instead of refuse.** A plan whose pensions exceed the target only late in life
  still gets a forecast. The cost is a total that is too low until the user reacts.
- **One-time payments skip the need.** They would pay the costs of a single month, which
  hides them in the monthly numbers of the year. The price is a larger draw from Cash, or an
  ETF sale with its tax, in that month. Rejected: spending them first, which was the rule before.
- **Cash before ETF, for every draw.** The ETF stays invested longer, and one rule for all
  draws is easy to follow. The price: the yearly ETF tax allowance can stay unused while
  Cash pays, and without a Notgroschen no Cash is left later. The forecast has constant
  gain rates, so it does not show the risk of selling ETFs in a bad market. Rejected: a
  split by balance weight, which was the rule before, and a switch between both.
- **The withdrawal is what is left after everything.** Rejected: leaving the insurance to the
  user, because it depends on the same income as the tax and can be due without any income.
- **One order for the income.** It only decides which income counts as surplus and what
  the chart of the living costs shows ([cashflow.md](cashflow.md)). Depot money comes
  last, because it already belongs to the user and its rest is invested again.
- **Rejected: treat surplus as spent.** The target is what the user wants to receive, so
  spending more would contradict the input.

## Requirements

- **WDR-01** Post-retirement net withdrawal target deducted from the withdrawable assets,
  Cash before ETF (WDR-12); individual balances floor at zero, while any unmet need is
  borrowed so total wealth may go negative.
- **WDR-02** Inflation-adjusted withdrawal targets from today's currency to each
  retirement month.
- **WDR-03** Withdrawals begin at the retirement month; individual asset balances floor
  at zero, and any unmet need accrues as debt that drives total wealth negative and
  compounds at the debt interest rate, but never below the Privatinsolvenz floor.
- **WDR-04** Gross withdrawal is computed so that the user receives the net target and all
  taxes and contributions are paid (subject to available balance).
- **WDR-05** Retirement withdrawals inflated from today's currency before gross-up and
  allocation.
- **WDR-06** Regular income beyond the month's need (withdrawal, tax and insurance) repays
  debt, then goes to the active ETF assets by balance weight, or without an ETF to the
  active regular Cash assets. This holds for the state pension, VBLklassik, part-time income
  and the monthly payouts of a bAV and an Altersvorsorgedepot.
- **WDR-07** Surplus income without an active ETF or regular Cash asset does not stop the
  forecast. It is reported in `uninvested_income` and raises neither the total nor
  `net_cashflow`. A bAV payout without such an asset lowers both, because it leaves the
  bAV. The column is absent if there is no such income.
- **WDR-08** The web app then shows a pop-up warning, in English or German, that asks for
  an ETF or Cash asset. It appears once when the problem starts, and again only after the
  problem was solved and came back.
- **WDR-09** The withdrawal is what is left after income tax, ETF tax, and health and care
  insurance. Contributions that are due without any income come from the assets, or are
  borrowed.
- **WDR-10** An inheritance, a bAV paid out all at once and the one-time payment of an
  Altersvorsorgedepot do not pay the need of their month. What their own tax leaves repays
  debt, then goes to the active ETF assets, or without an ETF to the active regular Cash
  assets, before the need is drawn. This holds before and in retirement.
- **WDR-11** Without an active ETF or regular Cash asset, what a one-time payment leaves
  after tax and debt pays the need that the regular income leaves open, and the rest is
  reported in `uninvested_income`.
- **WDR-12** Every draw (need of a month, purchase, loan payment, repayment of debt, depot
  contribution after retirement) takes regular Cash down to 0 and a Notgroschen down to
  its buffer amount before it sells any ETF, before and in retirement. Several assets of one
  type share it by available balance. While Cash covers a draw, no ETF is sold, no
  allowance is used and no ETF tax is due. A plan with only ETF or only Cash gives the same
  result as with the split by balance before.
