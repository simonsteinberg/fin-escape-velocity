# Part-time income

## Purpose

Income from part-time work during a period the user chooses, before or in retirement.

## Inputs and defaults

| Field | Default | Notes |
|---|---|---|
| Start age (`job_start_age`) | 60 | Whole years, ≥ 0. At or below the current age, the income is already running. |
| End age (`job_end_age`) | 67 | Whole years, above the start age. |
| Gross monthly income (`job_gross_monthly_income`) | 0 EUR | In today's money, finite and ≥ 0. |

A part-time income holds no running balance. It has no gain rate, no contribution, no
output column and no chart line. Its income and both ages have scenario sliders (see
[uncertainty.md](uncertainty.md)).

## Rules

**Period.** The income is paid from the month in which the start age is reached until the
month before the end age is reached. From 60 to 67, the last payment falls in the month
before the 67th birthday. Month 0 is only the starting state, so an income that is
already running is first paid in month 1.

**Amount.** `income(month) = job_gross_monthly_income × (1 + inflation)^(months / 12)`, with the
months since the forecast start. The withdrawal target rises in the same way
([withdrawals.md](withdrawals.md#rules)). Several incomes add up, also when their periods
overlap.

**Tax and insurance** follow from the gross wage and all other income of the year
([income-tax.md](income-tax.md#use-in-the-forecast)): nothing but the own pension share for a mini-job, contributions
and tax above the limit.

**In retirement** (`_apply_income`):

1. The gross pensions and the monthly gross bAV payout pay for the need of the month: the
   withdrawal, the tax and the insurance.
2. The part-time income covers what they leave open.
3. The monthly payout of an Altersvorsorgedepot covers what the income leaves open.
4. What is left of any income ([withdrawals.md](withdrawals.md#surplus-income))
   repays debt. The rest goes to the ETF assets by balance weight, or to Cash if there
   is no ETF (`_credit_to_portfolio`).

**Before retirement** what tax and contributions leave of the income is invested like a pension that starts before
retirement ([contributions.md](contributions.md#rules)): in the ETF with the highest gain
rate, or in Cash if there is no ETF. The repayment of old debt follows in the same month
([debt.md](debt.md#rules)).

**Bookkeeping.** The income comes from outside the portfolio, so `net_cashflow` contains the
whole gross income, less the withdrawal. Its tax is in `taxes`, its contributions are in
`social_insurance`.

**Nothing is lost.** An active income that is paid at least once needs an active ETF or
Cash asset that is not a Notgroschen. Without one, the forecast is refused, because the
surplus would have nowhere to go.

Example without growth, inflation, tax and insurance: living costs of 2,000 EUR, a pension of
1,200 EUR and a part-time income of 1,000 EUR. The income covers the missing 800 EUR, and
200 EUR are invested.

**Simplifications**

| Simplification | Effect on the result |
|---|---|
| The income earns no extra state pension points, even if contributions are paid from it. | The pension is too low, so the forecast is too low. |

## Decisions

- **Income before taxes.** The app knows the other income of the year and calculates the
  tax and the contributions.
- **A saved net income is converted once** to the gross income that leaves this amount if it
  is the only income of a single person. Rejected: using the other inputs of the plan,
  because the result would depend on values that may change later.
- **Rejected: an own annual raise.** The amount rises with inflation like the withdrawal
  target, so it keeps its real value. That is easy to explain.
- **Refusal without an ETF or regular Cash asset.** The plan is refused even if the living
  costs would always use up the income, in return for one simple rule.

## Requirements

- **JOB-01** A part-time income is paid from the month the start age is reached until the
  month before the end age is reached. If the start age is at or below the current age, it
  is paid from month 1. A period outside the plan has no effect.
- **JOB-02** The amount is in today's money and rises with the average inflation rate
  like the withdrawal target. In the scenario of the total, it follows the
  scenario inflation rate ([uncertainty.md](uncertainty.md#calculation)).
- **JOB-03** In retirement the income covers the need that the gross pensions and
  the monthly gross bAV payout leave open, before a monthly Altersvorsorgedepot payout and the assets do.
  What is left repays debt, then goes to the ETF assets by balance weight, or to Cash if
  there is no ETF.
- **JOB-04** Before retirement the income less its tax and contributions goes to the asset that also receives a
  pension starting before retirement.
- **JOB-05** Several incomes add up, also when they overlap. An inactive income has no
  effect. An income has no balance column.
- **JOB-06** `net_cashflow` contains the gross income. Without growth and interest, total wealth
  changes by exactly the income minus the withdrawal, the tax and the contributions.
- **JOB-07** The forecast is refused if an active income has a negative or non-finite
  amount, a negative start age or an end age that is not above the start age, or if it is
  paid while no active ETF or regular Cash asset exists.
- **JOB-08** The web app offers the type in English ("Part-time income") and German
  ("Teilzeiteinkommen") with the three inputs. A new row is valid, the values are saved
  and loaded, and states from before this type load with unchanged results.
- **JOB-09** A part-time income is entered before taxes. A mini-job leaves the wage less the
  own pension share. An income saved after taxes loads as the gross income that leaves this
  amount as the only income, also in the scenario, and a second load changes nothing.

## Out of scope

- A raise of its own that differs from inflation.
- Start and end in the middle of a year of life.
