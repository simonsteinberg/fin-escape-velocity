# Withdrawals

## Purpose

The monthly withdrawal target in retirement and how the assets pay for it.

## Inputs and defaults

### Withdrawal plan (`WithdrawalPlan`)

- A single **net monthly withdrawal target**: the amount the user has left each month after
  income tax, ETF tax, and health and care insurance. The engine adds all of them.
- Allocation strategy: **proportional** to withdrawable asset balances. (The
  `AllocationStrategy` enum exists for future strategies; only `PROPORTIONAL` is
  currently valid.)
- The target is specified in **today's currency** and inflated to each retirement
  month.
- An optional `StatePension` that pays for a part of the need each month.

## Rules

1. Inflate the base net target to the current month.
2. Add the **income tax** and the **contributions** of the month ([income-tax.md](income-tax.md#use-in-the-forecast)). The sum is the
   **need** of the month. Contributions can be due without any income: a voluntary member
   pays them from the assets.
3. Subtract the month's income before tax, in this order, until nothing is left to cover:
   1. the **state pension** and the **VBLklassik pension**
      ([vblklassik.md](vblklassik.md#rules)),
   2. the **bAV payout**, monthly or all at once ([bav.md](bav.md#rules)),
   3. the **part-time income** ([part-time-income.md](part-time-income.md#rules)),
   4. the **inheritance** after its own tax ([inheritance.md](inheritance.md#rules)),
   5. the **Altersvorsorgedepot payout**, monthly or one-time
      ([altersvorsorgedepot.md](altersvorsorgedepot.md#rules)).

   What is left over is **surplus income** (see below).
4. Determine **withdrawable** assets: ETF and Cash. (State and VBLklassik pensions and part-time income are
   not withdrawable balances; a Cash asset marked as a Notgroschen
   counts only above its buffer amount,
   [notgroschen.md](notgroschen.md#rules), and a bAV and an Altersvorsorgedepot pay
   out by their own plan only, [bav.md](bav.md#rules),
   [altersvorsorgedepot.md](altersvorsorgedepot.md#rules).)
5. **Gross up** the rest of the need to cover ETF capital-gains tax on the taxable gains
   portion, accounting for any remaining annual allowance (`_gross_up_withdrawal`).
6. Allocate the grossed-up amount **proportionally** by balance across
   withdrawable assets, capped at the total available (each balance floors at 0).
7. Reduce each asset's cost basis proportionally to the fraction withdrawn.
8. Tax the ETF taxable gains beyond the remaining allowance at the effective
   rate; record taxes and net cashflow.
9. If the assets could not cover the rest of the need, the unmet remainder is
   **borrowed**: it is added to the running debt and recorded as net cashflow, so
   total wealth is allowed to go below zero. Debt left from earlier months is repaid
   after the withdrawal, from what ETF and Cash still hold (see
   [debt.md](debt.md#rules)).

### Surplus income

Income that a month does not need for the withdrawal, the tax and the insurance, monthly or one-time, is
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
- **The withdrawal is what is left after everything.** Rejected: leaving the insurance to the
  user, because it depends on the same income as the tax and can be due without any income.
- **One order for the income.** It only decides which income counts as surplus and what
  the chart of the living costs shows ([cashflow.md](cashflow.md)). Depot money comes
  last, because it already belongs to the user and its rest is invested again.
- **Rejected: treat surplus as spent.** The target is what the user wants to receive, so
  spending more would contradict the input.

## Requirements

- **WDR-01** Post-retirement net withdrawal target deducted proportionally across
  withdrawable assets; individual balances floor at zero, while any unmet need is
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
- **WDR-06** Income beyond the month's need (withdrawal, tax and insurance), monthly or one-time, repays
  debt, then goes to the active ETF assets by balance weight, or without an ETF to the
  active regular Cash assets. This holds for the state pension, VBLklassik, the bAV
  payout, part-time income, inheritance and the Altersvorsorgedepot payout.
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
