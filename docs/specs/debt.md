# Debt and Privatinsolvenz (negative total wealth)

## Purpose

What happens when the assets cannot cover the withdrawals, and how the debt is repaid.

## Inputs and defaults

**Privatinsolvenz** — `PRIVATINSOLVENZ_SCHWELLE_EURO` (currently **€100,000**, a
positive amount) is the most negative total wealth a forecast may reach. It is a
config-only constant (no UI control). See [Rules](#rules).

## Rules

When a month's withdrawal exceeds the available assets, the unmet net need is
booked as **debt** — a running, non-negative balance held in engine state. Total
wealth is the asset sum **minus** this debt, so it may go negative once assets
are exhausted. Each month any outstanding debt compounds by the monthly
equivalent of the profile's `debt_interest_rate` (`_apply_debt_interest`). Net
inheritance proceeds **repay** outstanding debt before the remainder is invested, and
so does other money handed to the user, such as a tax refund or surplus income.
Debt is not a separate output column; it is reflected only in a reduced (possibly
negative) `total`.

**Monthly repayment from savings.** Every month, before and in retirement,
`_repay_debt` repays outstanding debt from the active ETF and regular Cash assets and
from what a Notgroschen holds above its buffer amount, [Cash first](withdrawals.md#cash-before-etf)
and as far as the money goes. There is no switch.

- **Order.** It runs after the month's contributions or living costs, and before the
  Notgroschen refill and the purchases and loan payments. Debt that a purchase or a
  loan payment causes is therefore repaid from the following month on. A bAV or
  depot payout arrives before this step and repays debt in its own month.
- **Never used:** the balance of a bAV ([bav.md](bav.md#rules)), a Notgroschen (up to its
  [buffer amount](notgroschen.md#rules)) and an
  Altersvorsorgedepot. An investment loan is not overdraft debt and keeps its own
  repayment plan ([investments.md](investments.md#rules)).
- **Tax.** The ETF is sold like for a withdrawal (`_sell_assets`): the sale is grossed
  up, uses the yearly allowance and adds its tax to `taxes`. A plan only borrows when
  ETF and Cash are empty, and income repays debt first, so the sold shares are normally
  new and without gains.
- **Accounting.** Borrowing already put the spending into `net_cashflow`, so a
  repayment is an internal transfer, like the Notgroschen refill
  ([notgroschen.md](notgroschen.md#rules)). It lowers total wealth only by the tax.

Example without interest, gains and tax: a debt of 1,200 EUR and contributions of
500 EUR a month into Cash. The debt is 700 EUR after one month, 200 EUR after two, and
zero after three, when 300 EUR stay in Cash.

**Privatinsolvenz floor.** As the last step of each month, the debt is capped so that
total wealth cannot fall below `-PRIVATINSOLVENZ_SCHWELLE_EURO`
([Inputs and defaults](#inputs-and-defaults)): `_apply_insolvency_floor` sets
`debt = min(debt, asset_total + floor)`. Because the cap is applied to the carried-over
state (not just the output row), a capped debt **stops compounding** — so it stays
pinned at the floor while insolvent, yet a later inheritance large enough to repay the
capped debt can lift the forecast back into the green. A forecast may therefore enter
Privatinsolvenz, escape via an inheritance, and re-enter it later; the total stays at
the floor for any span where no rescue follows, including permanently once none can.

## Decisions

- **Trade-off.** Selling the ETF costs tax now and gives up gains if the ETF earns more
  than the debt costs. In return the plan stops paying interest, and the rule is easy to
  explain.
- **Rejected: a switch.** It is one more input, and carrying debt next to savings is
  rarely wanted.
- **Rejected: repay only when the debt rate is above the gain rate.** It is harder to
  explain, and the gain is uncertain while the debt interest is not.
- **Reason for the order.** Debt is expensive, and the Notgroschen refill is voluntary.

## Requirements

- **DEBT-01** When withdrawals exhaust the assets, the unmet need is borrowed so total
  wealth can go negative; the debt compounds monthly at the configured annual debt
  interest rate and is repaid by net inheritance proceeds and from savings (DEBT-04).
- **DEBT-02** Total wealth (excluding any outstanding investment loan, which is secured
  borrowing rather than an overdraft) is floored at the configured Privatinsolvenz
  threshold (`-PRIVATINSOLVENZ_SCHWELLE_EURO`); the capped debt stops compounding, so a
  later inheritance can repay it and lift the forecast back out of insolvency, and the
  total stays at the floor for any span without such a rescue.
- **DEBT-03** Total wealth, excluding any outstanding investment loan, never drops below
  `-PRIVATINSOLVENZ_SCHWELLE_EURO`; a forecast can enter the floor, escape via a later
  inheritance that repays the capped debt, and re-enter it, staying pinned at the floor
  whenever no rescue follows.
- **DEBT-04** Every month, before and in retirement, outstanding debt is repaid from the
  active ETF and regular Cash assets, and from a Notgroschen above its buffer amount,
  Cash first, as far as they go. This happens
  after the contributions or living costs and before the Notgroschen refill, purchases
  and loan payments, so debt caused by a purchase is repaid from the next month on.
- **DEBT-05** A repayment never takes money from the balance of a bAV, a
  Notgroschen (up to its buffer amount) or an Altersvorsorgedepot,
  and it leaves investment loans to their own
  repayment plan.
- **DEBT-06** An ETF sale for a repayment is taxed like any other sale, including the
  yearly allowance. The repayment does not appear in `net_cashflow` and lowers total
  wealth only by the tax on the sale.
- **DEBT-07** When the savings cover the debt, it is exactly zero afterwards, so a depot
  contribution after an early retirement resumes in the same month. A forecast that
  never has debt is not changed by the repayment rule.
