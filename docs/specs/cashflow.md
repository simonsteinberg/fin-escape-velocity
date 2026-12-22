# Living costs and yearly check

## Purpose

Shows who pays for the living costs in each year of retirement, and what changes the
total from the start to the end of a year. Both make the forecast checkable.

## Rules

### One simulation

`forecast.explain_forecast()` runs the forecast once and returns the frame of
`forecast_wealth()` together with a second monthly frame, the **cashflow**. The engine
books each amount into `cashflow.MonthFlows` in the step that moves the money. The
functions in `cashflow.py` only add months up, so no rule of the forecast exists twice.

### Sources of the living costs

In every retirement month, the inflated withdrawal target
([withdrawals.md](withdrawals.md#rules)) is paid by these sources, used in this order:

1. income: state pension, VBLklassik, bAV payout, part-time income, inheritance,
   Altersvorsorgedepot payout,
2. assets, by balance weight: ETF and Cash,
3. borrowed money.

- Every amount is after tax and holds only the used part, so the **sources add up to the
  target**. The ETF part is the amount sold minus the tax on that sale.
- What a Notgroschen gives above its buffer amount counts as Cash.
- Sales for anything else do not count: purchases, loan payments, the repayment of debt,
  the Notgroschen refill and depot contributions.
- Next to the sources stand the tax on the ETF sale and the surplus income
  ([withdrawals.md](withdrawals.md#surplus-income)): invested, used to repay debt, or
  not invested.

### Years

Months are grouped by `age_years`, from N years 0 months to N years 11 months. The living
costs of a year are the average over its months in retirement. The first and the last
year can be shorter: the end age itself is a single month. The label then names the
number of months. Month 0 of the forecast is only the starting state and does not count.

**Today's money** divides each month by its price level (the average inflation rate)
before the average, so the target line is flat at the entered withdrawal.

### Yearly check

For each year of age, in the money of that year:

```
total at the end = total before the first month
  + contributions
  + income invested or used to repay debt
  + depot subsidy
  + growth
  - living costs from assets or borrowed
  - living costs from the bAV payout
  - living costs from the Altersvorsorgedepot payout
  - bAV payout that no asset can receive
  - purchases
  - taxes on sales and payouts
  - loan interest
  - debt interest
  + debt written off by the Privatinsolvenz cap
```

- The total is the one of the forecast, so debt and loans are subtracted
  ([forecast.md](forecast.md#outputs)).
- **Income** counts after tax and comes from outside: pensions, part-time income and
  inheritance. The tax on an inheritance never reaches the assets, so it is not in the
  check. It is in the `taxes` column of the forecast.
- **Payouts** of a bAV or an Altersvorsorgedepot are no such income. They come out of the
  total, so their tax counts, and so does the part spent on living costs. The rest only
  moves to another asset.
- **A bAV payout that no asset can receive** leaves the total. It has its own component,
  next to the `uninvested_income` that reports it.
- **Living costs** count only as far as the user's own assets or new debt pay for them.
  Income that is spent at once changes no wealth.
- **Purchases** count with the full price in the month of the purchase, paid or
  financed: a loan lowers the total at once. The loan payments then change nothing, only
  the interest does.
- Moves inside the wealth are no component: repaying debt, the Notgroschen refill,
  depot contributions in retirement and invested payouts. Only their tax counts.
- No component is calculated from the change of the total. The **difference** is what the
  components leave open, so it is a real check. It passes when the difference is below
  one cent, or below a billionth of the largest amount of that year, which is the
  rounding error of the calculation.
- **Lost income** would never reach the total, so the difference alone cannot show it.
  The engine therefore books all net income where it is earned. The check also fails if
  that is not the same as the income spent on living costs, credited and reported as
  uninvested. The page shows the larger of the two errors. A payout comes out of the
  total, so the difference covers it: it finds a payout that is lost, one that is paid but
  not taken from the balance, and a tax that is withheld but not booked.

### Display in the web app

The section "Who pays for my living costs?" stands between the forecast chart and the
yearly table.

- **Chart:** one stacked bar per year of age in retirement with a series for each source
  that occurs, and the target as a line on top. Each source has a fixed color.
  Borrowed money is red (`--borrowed`) and striped, and stands at the top. The tooltip
  lists the sources of that year with their amounts.
- **In today's money:** a switch, off by default, for the chart and the calculation of
  the year. It is saved like the log-scale switch (`todays_money`); a state saved before
  it existed loads with the switch off.
- **Year in detail:** a click on a bar or the select box chooses any year of the
  forecast, at first the first year in retirement. The choice stays when an input
  changes, as long as the year exists. The page shows two calculations:
  - the monthly average: target, minus each income, equals the need from the assets,
    split into ETF, Cash and borrowed; below it the tax on the sale and the
    surplus income. It says whether it uses today's money.
  - the yearly check with its difference and whether it passed. It always uses the money
    of that year.
- **Rounding:** amounts are whole units of the currency. They are rounded so that the
  shown rows add up exactly to the shown sum (largest remainder method), so a row can be
  up to one unit away from its exact value.
- Without a withdrawal target or without a month in retirement, a short text stands in
  place of the chart. The yearly check stays available.
- The section uses the entered values, never the scenario
  ([uncertainty.md](uncertainty.md)).

## Decisions

- **A second frame instead of new columns.** `forecast_wealth()`, the table, the CSV
  export and the CLI stay as they are. Rejected: about 20 more CSV columns, because the
  page already shows these numbers and the export would be hard to read.
- **Records only on request.** The retirement search runs the engine about 90 times and
  needs no explanation, so it runs without records.
- **Net income in the check.** Rejected: gross income minus its tax, because most of that
  money never touches the assets.
- **The check stays in the money of its year.** The start and the end of a year have
  different price levels, so inflation would be one more component to explain.
- **Years of age, not years since retirement.** The bars then match the axis of the
  forecast chart. The rows of the yearly table hold the total at N years 0 months, so the
  check names the exact months it covers.
- **An own component for the uninvested bAV payout.** Rejected: counting it as living
  costs, because the user did not need it. Rejected: leaving it in the bAV, because the
  contract pays it out.
- **Rejected: a scenario in this chart.** Two sets of stacked bars are hard to read.

## Requirements

- **FLOW-01** In every retirement month the sources of the living costs, after tax, add
  up to the inflated withdrawal target. They come from the same simulation as the
  forecast.
- **FLOW-02** Each source holds what it pays: used income only, the ETF sale minus its
  tax, a Notgroschen above its buffer amount as Cash, and borrowed money. Purchases, loan
  payments, repaid debt, refills and depot contributions are not in it.
- **FLOW-03** A year is N years 0 months to N years 11 months. Its amounts are the
  averages over its existing months in retirement.
- **FLOW-04** The chart has one stacked bar per year in retirement, only the sources that
  occur, borrowed money in the warning color, and the target as a line. Each bar reaches
  the line.
- **FLOW-05** A switch shows the chart and the calculation of the year in today's money.
  It is saved and restored, and older saved states load.
- **FLOW-06** Without a withdrawal target or a month in retirement, a short text replaces
  the chart.
- **FLOW-07** A click on a bar or the select box chooses a year. Its calculation goes
  from the target over each income to the need from the assets and its parts, and names
  the tax on the sale and the surplus income. The shown numbers add up exactly.
- **FLOW-08** In every month the booked components explain the whole change of the total.
  No component is calculated from that change. All net income is spent on living costs,
  credited or reported as uninvested. A bAV payout that is lost, that stays in the balance
  or whose tax is not booked fails the check.
- **FLOW-09** For the chosen year the page shows the components from the opening to the
  closing total and the difference, and says whether the check passed. An unexplained
  difference or lost income is shown as a failed check.
- **FLOW-10** The colors of the chart are the tokens of the active color scheme, also
  after a change of the scheme.

## Out of scope

Shares of single assets of the same type, and where the money for purchases comes from.
