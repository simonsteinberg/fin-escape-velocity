# Range of the total (worst and best case)

## Purpose

The worst and best case of the total, and how the web app shows them.

## Inputs and defaults

ETF, bAV, Cash and Altersvorsorgedepot rows also take an optional lower and upper
bound on the annual gain rate (`annual_gain_rate_lower`, `annual_gain_rate_upper`,
[Rules](#rules)). The other types have no gain input and therefore no bounds.

## Rules

### Calculation

The user can put an optional lower and upper bound around three kinds of rates:
the annual gain of each ETF, bAV, Cash and Altersvorsorgedepot asset, the annual
pension adjustment, and the average inflation rate. `uncertainty.total_range` then
reruns the deterministic forecast for two cases, each for the whole horizon and
with every bounded rate at its end at once:

| Case | Gain of every asset | Pension adjustment | Inflation |
|---|---|---|---|
| Unfavourable | lower bound | lower bound | **upper** bound, because withdrawals grow with it |
| Favourable | upper bound | upper bound | **lower** bound |

With a part-time income, two more cases are run (see below). A missing bound keeps the
normal rate, so bounds can be one-sided. The result is a worst and a best case within
the user's own bounds. It is not a confidence interval and says nothing about how likely
a result is.

- **The forecast is unchanged.** `forecast_wealth` validates the bounds but never
  uses them; its frame has the same columns and values with and without them. A run
  is skipped when its rates equal those of an earlier run, so a forecast without bounds
  costs nothing extra.
- **The range always contains the forecast.** The edges are, month by month, the
  lowest and the highest total of all runs: the forecast and the cases. This
  matters because a better rate does not raise the total in every plan. Example: an
  inheritance is split across the ETFs by balance, so a better rate for a weak ETF
  draws money away from a stronger one, and the favourable run can end below the
  forecast. Only these runs are compared. Where the total does not move in one
  direction with a rate, a mix of rates inside the bounds can lie slightly outside
  the range.
- **Validation.** Lower bound ≤ rate ≤ upper bound, and both bounds > −100%. Without
  an own gain rate, the type default is compared. If the user later moves the rate
  past a bound, the forecast is refused with a message that names the asset or field,
  the rate and the bound. Bounds of inactive assets have no effect and are not
  checked.
- **Type changes.** When a row gets another type and its gain rate moves to the new
  type's default, its bounds are dropped, because they belonged to the old rate.
- **Part-time income** ([part-time-income.md](part-time-income.md#rules)) rises with the
  inflation rate of each case, like the withdrawals. Before retirement, and while it is
  higher than the living costs that the pensions leave open, high inflation raises the
  total. So if an active income above 0 € exists, the two cases are also run with the
  inflation ends exchanged (lowest gains with the lowest inflation, highest gains with
  the highest), and the edges are the extremes of all five runs.
- **What stays fixed.** The retirement adaption of a Notgroschen
  ([notgroschen.md](notgroschen.md#rules)) is a rate of its own, not the average
  inflation rate. It has no bounds and is the same in all runs. Contributions,
  their adaption, loan and debt interest, tax rates and the salary increase also keep
  their values.

### Display in the web app

**Range of the total.** While a bound is set ([Rules](#rules)), a transparent area in
the color of the total line lies behind all lines, without border, symbols or a legend
entry of its own. `ui_view.yearly_total_range` samples it at the rows of the yearly
view, and `ui_view.add_total_range` appends it as an ECharts **custom series** that
`fevRenderRange` in `static/frame.js` draws as one closed shape. A stacked area (lower
edge plus difference) was ruled out: stacking adds up values, which is wrong on a log
axis, and ECharts stacks negative and positive values separately, so it breaks with
debt. The shape maps both edges through the axis itself, so it works on both scales and
is clipped to the plot area. On the log axis its values get the same 1 € minimum as the
lines. It uses the same curve as the smoothed lines, so an edge without a bound runs
exactly along the total line.

The area shares the name of the total line, so ECharts gives both one color (in both
schemes) and one legend entry that hides and shows them together. It comes last, so
no line changes its color. The total's tooltip entry reads
`1,670,724 (940,799 to 2,241,062)`, the area itself has no entry, and the tooltip
stays inside the chart. The summary line adds the range at the end age. Without
bounds, the chart options are the same as before. NiceGUI merges chart updates by
position unless the number of series changes, so `frame.js` replaces the options
whenever the kind or name of any series changes, and carries over which series the
user has hidden.

The bound inputs sit in one half-width cell next to their rate, are empty by default and
show "optional". Below 560px the rate and its pair of bounds take a full row each, so
the labels stay readable. The chart title has a help icon that explains the area.

## Requirements

- **RANGE-01** Optional lower and upper bounds on the annual gain of ETF, bAV, Cash and
  Altersvorsorgedepot assets, on the pension adjustment and on the average inflation
  rate. The chart then shows the worst to best case of the total as a shaded area behind
  the lines, with the values in the tooltip and, for the end age, in the summary. Bounds
  are saved, loaded and reset with the other inputs.
- **RANGE-02** For one ETF without taxes or withdrawals, gain bounds of 4% and 8% give
  edges that match compound interest at 4% and 8%. The unfavourable case combines the
  lowest gains, the lowest pension adjustment and the highest inflation; the forecast
  lies inside the range in every month of 150 random plans; a one-sided bound leaves the
  other edge on the forecast.
- **RANGE-03** With bounds set, the forecast frame, the table and every line keep their
  values and colors. The area has the color of the total line in both schemes, lies
  behind the lines, disappears and returns with the legend entry "total" (also across a
  scheme change and a forecast update), and works on the log axis and with a negative
  total.
- **RANGE-04** States and profiles saved before the bounds existed load with no bounds
  and unchanged results. A rate outside its bounds is refused with a message that names
  it.
- **RANGE-05** With a part-time income, the range also contains the lowest gains with the
  lowest inflation and the highest gains with the highest inflation. Without one, or with
  an inactive one, the range is the same as before.
