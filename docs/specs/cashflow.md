# Living costs and yearly check

## Purpose

Shows who pays for the living costs in each year of retirement, and what changes the
total from the start to the end of a year. Both make the forecast checkable.

## Rules

### One simulation

`forecast.explain_forecast()` runs the forecast once and returns the frame of
`forecast_wealth()` together with a second monthly frame, the **cashflow**. The engine
books each amount into `cashflow.MonthFlows` in the step that moves the money. A third frame
holds one row for each one-time payment. The
functions in `cashflow.py` only add months up, so no rule of the forecast exists twice.

### Sources of the living costs

In every retirement month, the **need** is the inflated withdrawal
([withdrawals.md](withdrawals.md#rules)) plus the income tax, the contributions to the
health, care and other social insurance ([income-tax.md](income-tax.md#use-in-the-forecast))
and the tax on the ETF sale that pays for these three. These sources pay for it, used in
this order:

1. regular income before tax: state pension, VBLklassik, monthly bAV payout, part-time
   income, monthly Altersvorsorgedepot payout,
2. assets: Cash first, then ETF ([withdrawals.md](withdrawals.md#cash-before-etf)),
3. borrowed money.

- Every source holds only the used part, so the **sources add up to the need**. The ETF part
  is the full amount sold.
- The **tax on the ETF sale** is known only after the sale. The engine pays the withdrawal,
  the income tax and the contributions, and finds the tax by the gross-up
  ([withdrawals.md](withdrawals.md#rules), which uses "need" for the amount before this
  tax). Here it is a part of the need, because the user has to raise it as well.
- A one-time payment is no source: it goes to debt, ETF or Cash
  ([withdrawals.md](withdrawals.md#one-time-payments)) and has its own calculation below.
  Only without an active ETF or regular Cash asset does it pay a part of the need. That part
  is after its tax, comes after the regular income and counts as bAV payout or inheritance.
- What a Notgroschen gives above its buffer amount counts as Cash.
- Sales for anything else do not count: purchases, loan payments, the repayment of debt,
  the Notgroschen refill and depot contributions. The tax on these sales is not in the need
  either, only in the yearly check.
- Next to the sources stands the surplus income
  ([withdrawals.md](withdrawals.md#surplus-income)): invested, used to repay debt, or
  not invested. The **tax on the interest of Cash** stands there, too. It is withheld from the
  interest ([etf-and-tax.md](etf-and-tax.md#interest-on-cash)), so nobody has to pay it and it
  is not in the need.

Example: a withdrawal of 2,000 EUR, insurance of 300 EUR and a tax of 200 EUR on the ETF sale
need 2,500 EUR. The ETF gives 2,480 EUR and Cash 20 EUR.

### Years

Months are grouped by `age_years`, from N years 0 months to N years 11 months. The living
costs of a year are the average over its months in retirement. The first and the last
year can be shorter: the end age itself is a single month. The label then names the
number of months. Month 0 of the forecast is only the starting state and does not count.

**Today's money** divides each month by its price level (the average inflation rate)
before the average, so the line of the withdrawal is flat at the entered amount.

The **tax rate of a year** is its income tax divided by its gross income (pensions, payouts
and wages) in retirement. One-time payouts and the tax they bear are in neither number, so it
is the rate of the regular income.

### One-time payments of the year

Every inheritance, bAV paid out all at once and one-time payment of an Altersvorsorgedepot
gets its own calculation in the year it arrives, before and in retirement:

```
  amount before tax
- tax
= amount after tax
    used to repay debt
    invested in ETF
    invested in Cash
    used for living costs    (only without an ETF or regular Cash asset)
    not invested             (only without an ETF or regular Cash asset)
```

The amounts are the full payment in the money of that year, not a monthly average and never
in today's money. The tax is the inheritance tax or the additional income tax that the payout
causes ([income-tax.md](income-tax.md#use-in-the-forecast)). "Living costs" includes the
regular tax and the insurance of the month. The engine books the amounts where it moves the
money, and the uses add up to the amount after tax.

### Yearly check

For each year of age, in the money of that year:

```
total at the end = total before the first month
  + contributions
  + income before tax
  + depot subsidy
  + growth
  - withdrawal
  - income tax
  - income tax on one-time payouts
  - health, care and social insurance
  - tax on ETF sales
  - tax on Cash interest
  - surplus income that no asset can receive
  - purchases
  - loan interest
  - debt interest
  + debt written off by the Privatinsolvenz cap
```

- The total is the one of the forecast, so debt and loans are subtracted
  ([forecast.md](forecast.md#outputs)).
- **Growth** is the one before tax, so it contains the full interest of Cash.
- **Income** comes from outside: pensions, part-time income and inheritance, before income
  tax. An inheritance counts after its own tax, which never reaches the assets. That tax is
  in the `taxes` column of the forecast.
- **Payouts** of a bAV or an Altersvorsorgedepot are no such income. They only move money
  that is already in the total, so only their tax and contributions count.
- **Surplus that no asset can receive** is subtracted, because the wealth never gets it.
- **Purchases** count with the full price in the month of the purchase, paid or
  financed: a loan lowers the total at once. The loan payments then change nothing, only
  the interest does.
- Moves inside the wealth are no component: repaying debt, the Notgroschen refill,
  depot contributions in retirement and invested payouts. Only their tax counts.
- No component is calculated from the change of the total. The **difference** is what the
  components leave open, so it is a real check. It passes when the difference is below
  one cent, or below a billionth of the largest amount of that year, which is the
  rounding error of the calculation.
- **Lost income** is a second check, by the use of the money instead of the total. The engine
  books all income and payouts where they are earned. The check also
  fails if they are not the same as the income used for the need, credited and reported as
  uninvested, with the tax that one-time payouts bear. The page shows the larger of the two errors. Together they find a payout that
  is lost, one that is paid but not taken from the balance, and a tax or contribution that
  is withheld but not booked.

### Display in the web app

The section "Who pays for my living costs?" stands between the forecast chart and the
yearly table. It has two cards: the chart, and below it the year in detail.

- **Chart:** one stacked bar per year of age in retirement with a series for each source
  that occurs, the need as a line on top, and the net withdrawal as a dashed second
  line. Each source has a fixed color.
  Borrowed money is red (`--borrowed`) and striped, and stands at the top. The tooltip
  lists the sources of that year with their amounts.
- **In today's money:** a switch, off by default, for the chart and the calculation of
  the year. It is saved like the log-scale switch (`todays_money`); a state saved before
  it existed loads with the switch off.
- **Year in detail:** a card of its own right below the chart. A note says that a click on
  a bar chooses the year; it is hidden when there is no chart. A hairline sets the
  calculations apart. A click on a bar or the select box chooses any year of the
  forecast, at first the first year in retirement. The choice stays when an input
  changes, as long as the year exists. The page shows these calculations below each other
  in this order, in one column of at most 560 px, so that the yearly check is last:
  - the monthly average: withdrawal, plus income tax, insurance and the tax on the ETF sale,
    equals the need. Minus each gross income, it equals what comes from the assets, split
    into Cash, ETF and borrowed. Below it stand the tax rate of the year, the surplus
    income and the tax on the interest of Cash. It says whether it uses today's money.
  - each one-time payment of the year under the name of its asset, with only the rows that
    occur. A note says that these are full amounts in the money of that year. For a payout it
    also says what the tax is, if there is any, and that contributions follow for ten years where they apply.
    Without a one-time payment this part is not shown.
  - the yearly check with its difference and whether it passed. It always uses the money
    of that year.
- **Rounding:** amounts are whole units of the currency. They are rounded so that the
  shown rows add up exactly to the shown sum (largest remainder method), so a row can be
  up to one unit away from its exact value.
- Without any need or without a month in retirement, a short text stands in
  place of the chart. The yearly check stays available.
- The section uses the entered values, never the scenario
  ([uncertainty.md](uncertainty.md)).

## Decisions

- **A second frame instead of new columns.** `forecast_wealth()`, the table, the CSV
  export and the CLI stay as they are. Rejected: about 20 more CSV columns, because the
  page already shows these numbers and the export would be hard to read.
- **Records only on request.** The retirement search runs the engine about 90 times and
  needs no explanation, so it runs without records.
- **Gross income in both calculations.** The tax belongs to the whole income of a year and
  not to one source. Rejected: net amounts per source, because they need a rule for sharing
  the tax.
- **The tax on the ETF sale is a part of the need.** The money has to come from the assets
  like the rest. Trade-off: the need then depends on how it is paid, so a year paid from
  Cash needs less than one paid from the ETF. Rejected: showing the ETF part after its tax
  and the tax next to it, because "needed in total" then leaves out money that is needed.
- **The tax on interest is not a part of the need.** It never leaves the account as a payment.
  Rejected: adding it to the need like the tax on the ETF sale, because the need would then
  contain money that nobody withdraws, and Cash would seem to pay for living costs.
- **The year in detail has its own card.** The note under its title keeps the relation to
  the chart. Rejected: a darker area or only a line inside the card of the chart, because
  the long tables then still read as part of the chart.
- **Two lines in the chart.** Rejected: tax and insurance as parts of the bars, because the
  bars show where the money comes from and not where it goes.
- **The check stays in the money of its year.** The start and the end of a year have
  different price levels, so inflation would be one more component to explain.
- **Years of age, not years since retirement.** The bars then match the axis of the
  forecast chart. The rows of the yearly table hold the total at N years 0 months, so the
  check names the exact months it covers.
- **An own component for uninvested surplus.** Rejected: counting it as withdrawal, because the user did not need it. Rejected: leaving a payout in the bAV, because the
  contract pays it out.
- **One calculation for each one-time payment.** Rejected: one sum for all of them, because
  it hides which payment repaid the debt. Rejected: monthly averages, because one twelfth
  of a single payment matches no amount the user knows.
- **Monthly payouts are not in it.** They pay the living costs and already stand there.
- **Rejected: calculations side by side.** On a wide window the yearly check stood beside
  the monthly calculation and not below the one-time payments.
- **Rejected: a scenario in this chart.** Two sets of stacked bars are hard to read.

## Requirements

- **FLOW-01** In every retirement month the sources add up to the need: the inflated
  withdrawal, the income tax, the contributions and the tax on the ETF sale for them. They
  come from the same simulation as the forecast.
- **FLOW-02** Each source holds what it pays: used gross income only, the full ETF sale with
  its tax, a Notgroschen above its buffer amount as Cash, and borrowed money. Purchases, loan
  payments, repaid debt, refills and depot contributions are not in it, and neither is the tax
  on sales for them.
- **FLOW-03** A year is N years 0 months to N years 11 months. Its amounts are the
  averages over its existing months in retirement.
- **FLOW-04** The chart has one stacked bar per year in retirement, only the sources that
  occur, borrowed money in the warning color, the need as a line and the net withdrawal as a
  second line. Each bar reaches the line of the need.
- **FLOW-05** A switch shows the chart and the calculation of the year in today's money.
  It is saved and restored, and older saved states load.
- **FLOW-06** Without any need or a month in retirement, a short text replaces
  the chart. Insurance is due in every month of retirement, so with the shipped rates there
  is always a need.
- **FLOW-07** A click on a bar or the select box chooses a year. Its calculation goes
  from the withdrawal, the income tax, the insurance and the tax on the ETF sale over each
  gross income to what the assets pay and its parts, and names the tax rate of the year and
  the surplus income. The shown numbers add up exactly.
- **FLOW-08** In every month the booked components explain the whole change of the total.
  No component is calculated from that change. All income is used for the need,
  credited or reported as uninvested. A bAV payout that is lost, that stays in the balance
  or whose tax is not booked fails the check, monthly or at once.
- **FLOW-09** For the chosen year the page shows the components from the opening to the
  closing total and the difference, and says whether the check passed. An unexplained
  difference or lost income is shown as a failed check.
- **FLOW-10** The colors of the chart are the tokens of the active color scheme, also
  after a change of the scheme.
- **FLOW-11** For the chosen year the page shows each one-time payment (inheritance, bAV
  paid out all at once, one-time payment of an Altersvorsorgedepot) with its amount before
  tax, tax, amount after tax and uses, as full amounts in the money of that year, before
  and in retirement, also two with the same name. A year without one shows none of it. The
  shown numbers add up exactly.
- **FLOW-12** The uses of every one-time payment, booked by the engine, add up to its
  amount after tax. Gross amount, tax and uses are not in the monthly calculation of the
  year, except what pays the need under WDR-11.
- **FLOW-13** At every window width the calculations of the chosen year stand below each
  other in one column of at most 560 px: the monthly one, the one-time payments and last
  the yearly check.
- **FLOW-14** The tax on the interest of Cash has its own component in the yearly check and
  its own row next to the monthly calculation of the year, if it occurs. It is not in the need,
  and the growth stays the one before tax.

## Out of scope

Shares of single assets of the same type, and where the money for purchases comes from.
