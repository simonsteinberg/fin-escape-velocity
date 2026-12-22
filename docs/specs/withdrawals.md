# Withdrawals

## Purpose

The monthly withdrawal target in retirement and how the assets pay for it.

## Inputs and defaults

### Withdrawal plan (`WithdrawalPlan`)

- A single **net monthly withdrawal target**, interpreted as the amount the user
  wants to *receive* (the engine grosses it up for ETF tax).
- Allocation strategy: **proportional** to withdrawable asset balances. (The
  `AllocationStrategy` enum exists for future strategies; only `PROPORTIONAL` is
  currently valid.)
- The target is specified in **today's currency** and inflated to each retirement
  month.
- An optional `StatePension` whose net amount offsets the target each month.

## Rules

1. Inflate the base net target to the current month.
2. Subtract the **net state pension** and the **net VBLklassik pension**
   ([vblklassik.md](vblklassik.md#rules)) for the month; floor at 0. Then subtract the
   **part-time income** ([part-time-income.md](part-time-income.md#rules)), then the
   **net Altersvorsorgedepot payout**
   ([altersvorsorgedepot.md](altersvorsorgedepot.md#rules)). What these two exceed the
   remaining need by is credited to the other assets.
3. Determine **withdrawable** assets: ETF and Cash always; bAV only once its bAV
   retirement age is reached. (State and VBLklassik pensions and part-time income are
   not withdrawable balances; a Cash asset marked as a Notgroschen is excluded, or
   counts only above its buffer amount,
   [notgroschen.md](notgroschen.md#rules), and so is an Altersvorsorgedepot,
   [altersvorsorgedepot.md](altersvorsorgedepot.md#rules).)
4. **Gross up** the net target to cover ETF capital-gains tax on the taxable gains
   portion, accounting for any remaining annual allowance (`_gross_up_withdrawal`).
5. Allocate the grossed-up amount **proportionally** by balance across
   withdrawable assets, capped at the total available (each balance floors at 0).
6. Reduce each asset's cost basis proportionally to the fraction withdrawn.
7. Tax the ETF taxable gains beyond the remaining allowance at the effective
   rate; record taxes and net cashflow.
8. If the assets could not cover the full net target, the unmet remainder is
   **borrowed**: it is added to the running debt and recorded as net cashflow, so
   total wealth is allowed to go below zero. Debt left from earlier months is repaid
   after the withdrawal, from what ETF and Cash still hold (see
   [debt.md](debt.md#rules)).

## Requirements

- **WDR-01** Post-retirement net withdrawal target deducted proportionally across
  withdrawable assets; individual balances floor at zero, while any unmet need is
  borrowed so total wealth may go negative.
- **WDR-02** Inflation-adjusted withdrawal targets from today's currency to each
  retirement month.
- **WDR-03** Withdrawals begin at the retirement month; individual asset balances floor
  at zero, and any unmet need accrues as debt that drives total wealth negative and
  compounds at the debt interest rate, but never below the Privatinsolvenz floor.
- **WDR-04** Gross withdrawal is computed so net cashflow equals the user's net target
  (subject to available balance).
- **WDR-05** Retirement withdrawals inflated from today's currency before gross-up and
  allocation.
