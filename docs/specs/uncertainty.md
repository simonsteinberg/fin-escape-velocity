# Scenario of the total

## Purpose

One scenario with changed rates, set with one slider per rate, and how the web app
shows its total next to the forecast.

## Inputs and defaults

| Field | Default | Notes |
|---|---|---|
| Slider of the annual gain (`annual_gain_rate_slider`) | 0 | ETF, bAV, Cash and Altersvorsorgedepot rows only. From −1 to +1. |
| Slider of the pension adjustment (`StatePension.adjustment_rate_slider`) | 0 | From −1 to +1. |
| Slider of the average inflation rate (`UserProfile.average_inflation_rate_slider`) | 0 | From −1 to +1. |

The other asset types have no gain input and therefore no slider.

## Rules

### Calculation

Each slider value `s` turns its rate into a scenario rate:

```
scenario rate = rate × (1 + s)
```

Example: an annual gain of 6% with `s = 0.5` gives 6% × 1.5 = 9%. The rule is the same
for every rate, also for a negative rate and for inflation, where a positive slider means
more inflation. Without an own gain rate, the type default is the rate.

There is exactly one scenario: every slider at its value at once.
`uncertainty.scenario_total` reruns the deterministic forecast with all scenario rates
for the whole horizon and returns its total for every month.

- **The forecast is unchanged.** `forecast_wealth` validates the sliders but never uses
  them; its frame has the same columns and values whatever the sliders are. The table,
  the CSV export and the CLI show the forecast alone.
- **No scenario without an effect.** If no slider moves a rate (all at 0, or only at a
  rate of 0 or on an inactive asset), there is no scenario run and nothing is shown.
- **Validation.** A slider value must be a number from −1 to +1. The scenario rate must
  be greater than −100%; otherwise the forecast is refused with a message that names the
  asset or field, the rate and the scenario rate. Sliders of inactive assets have no
  effect and are not checked.
- **Type changes.** When a row gets another type and its gain rate moves to the new
  type's default, its slider goes back to 0, because it was set for the old rate.
- **What stays fixed.** The retirement adaption of a Notgroschen
  ([notgroschen.md](notgroschen.md#rules)) is a rate of its own, not the average
  inflation rate, and has no slider. Contributions, their adaption, loan and debt
  interest, tax rates and the salary increase also keep their values. A part-time income
  ([part-time-income.md](part-time-income.md#rules)) rises with the scenario inflation
  rate in the scenario run.

The scenario is a what-if within the user's own settings. It is not a confidence
interval and says nothing about how likely a result is.

### Display in the web app

**Sliders.** Each slider sits in one half-width cell next to its rate. The scenario rate
stands above the slider, for example `Scenario: 9.0%`, and follows the slider while it is
dragged and the rate while it is typed. The bubble on the thumb shows the same scenario
rate (`9.0%`), never the slider value; without a rate there is no bubble. The forecast
runs again when the slider is released, not while it moves, with the value at the
release. The slider has no fill, because its value is a change in either direction, only
a button labelled `Reset` at 0: one click, tap, Enter or Space sets the slider to 0 and
runs the forecast as a release does. Each slider has an accessible name made of its
rate and the word "scenario", and each button one that says it resets that slider. Below
560px the rate and its slider take a full row each.

**Area of the total.** While a slider moves a rate, a transparent area in the color of
the total line lies between the forecast total and the scenario total, month by month
from the lower to the higher of the two (they may cross). It lies behind all lines,
without border, symbols or a legend entry of its own. There is no extra line for the
scenario. `ui_view.yearly_scenario_band` samples both totals at the rows of the yearly
view, and `ui_view.add_scenario_band` appends the area as an ECharts **custom series**
that `fevRenderRange` in `static/frame.js` draws as one closed shape. A stacked area was
ruled out: stacking adds up values, which is wrong on a log axis, and ECharts stacks
negative and positive values separately, so it breaks with debt. The shape maps both
edges through the axis itself, so it works on both scales and is clipped to the plot
area. On the log axis its values get the same 1 € minimum as the lines. It uses the same
curve as the smoothed lines, so one edge runs exactly along the total line.

The area shares the name of the total line, so ECharts gives both one color (in both
schemes) and one legend entry that hides and shows them together. It comes last, so no
line changes its color. The total's tooltip entry reads `1,670,724 (scenario:
2,241,062)`, the area itself has no entry, and the tooltip stays inside the chart. The
summary line adds the scenario total at the end age. Without a scenario, the chart
options are the same as without sliders. NiceGUI merges chart updates by position unless
the number of series changes, so `frame.js` replaces the options whenever the kind or
name of any series changes, and carries over which series the user has hidden. The chart
title has a help icon that explains the area.

## Decisions

- **Rejected: a lower and an upper bound per rate, with a worst and a best case.** Two
  inputs per rate made the panels long, and the cases mixed every rate at its
  unfavourable end, which needed extra runs for a part-time income. One slider per rate
  gives one scenario that the user sets directly.
- **Rejected: the slider value in the thumb bubble.** A value such as 0.5 says nothing
  without the rate; the scenario rate is what the user sets.
- **Rejected: formatting the bubble in the browser.** It would repeat the scenario rule
  and its rounding in JavaScript; the server already sends every move back to the slider.
- **Rejected: a separate reset button.** The button in the label place at 0 marks the
  target already and needs no extra space.
- **Rejected: the number 0 as the button text.** It does not say that a click resets the
  slider.
- **Rejected: a symmetric ± range per slider.** It brings back two cases per rate and
  hides which direction the user expects.
- **Rejected: a scenario line for every series.** The chart would have twice as many
  lines; only the total gets the area.
- **Rejected: an added offset (rate + s).** A relative change works the same way for
  rates of very different size, such as 6% gain and 1% pension adjustment.
- **Rejected: converting saved bounds into slider values.** A pair of bounds has no
  single slider value; saved bounds are dropped instead.

## Requirements

- **SCEN-01** The annual gain of every ETF, bAV, Cash and Altersvorsorgedepot row, the
  pension adjustment and the average inflation rate each have a slider from −1 to +1 in
  steps of 0.05, at 0 by default, with an accessible name. The scenario rate
  `rate × (1 + slider)` stands next to the slider and follows the slider and the rate
  while they change. The forecast runs again when the slider is released. Slider values
  are saved, loaded and reset with the other inputs.
- **SCEN-02** The scenario run uses every scenario rate at once. For one ETF without
  taxes or withdrawals, 6% with slider 0.5 gives a total that matches compound interest
  at 9%. The pension adjustment and the inflation rate are scaled in the same way, a
  part-time income follows the scenario inflation, and the slider of an inactive asset
  has no effect. If no slider moves a rate, there is no scenario.
- **SCEN-03** With sliders moved, the forecast frame, the table, the CSV, the CLI and
  every line keep their values and colors. Only the total gets an area between the
  forecast total and the scenario total, month by month between the lower and the higher
  of the two, in the color of the total line in both schemes, behind the lines. It
  disappears and returns with the legend entry of the total (also across a scheme change
  and a forecast update) and works on the log axis and with a negative total. The tooltip
  and the summary name the scenario total. Without a scenario the chart options are the
  same as without sliders.
- **SCEN-04** A slider value outside −1 to +1 or not a number, and a scenario rate at or
  below −100%, are refused with a message that names the asset or field. Inactive assets
  are not checked.
- **SCEN-05** States and profiles saved with the earlier lower and upper bounds load with
  all sliders at 0 and an unchanged forecast. When a row changes type and its gain rate
  moves to the new default, its slider goes back to 0.
- **SCEN-06** The thumb bubble of a scenario slider shows the scenario rate with the
  decimals of the text above the slider, never the slider value: while dragging, after
  the rate changes, after a reset and after inputs are loaded or reset. Without a valid
  rate there is no bubble. The bubble is not cut off at either end of the slider.
- **SCEN-07** One click or tap on the Reset button below a scenario slider, or Enter or
  Space on it, sets that slider to exactly 0, updates the scenario rate, runs the forecast
  again and saves the value. The button shows a pointer cursor and has a translated
  label, tooltip and accessible name; the name contains the label.
