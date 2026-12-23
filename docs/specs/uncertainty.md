# Scenario of the total

## Purpose

One scenario with changed values, set with one slider per numerical input, and how the
web app shows its total next to the forecast.

## Inputs and defaults

Each slider picks the **scenario value** of its input. No scenario value (the default)
means that the scenario uses the entered value.

| Where | Inputs with a slider |
|---|---|
| Profile | Retirement age, monthly withdrawal, average inflation rate, debt interest rate, taxable income of the partner (couples only) |
| State pension | Pension earned so far, annual income, salary increase, start age, pension adjustment |
| ETF, Cash, bAV, Altersvorsorgedepot | Current value, annual gain, monthly contribution, contribution adaption |
| ETF, Cash | Unrealized gains |
| Cash (Notgroschen) | Buffer amount, its yearly increase |
| bAV | bAV retirement age, payout end age (monthly payout only) |
| Altersvorsorgedepot | Children, Kindergeld end age, payout start and end age, one-time payment share |
| Inheritance | Gross amount, age at receipt |
| Investment | Amount, age, interest rate, monthly payment |
| VBLklassik | Pension or points earned so far, start age |
| Part-time income | Gross monthly income, start age, end age |

**No slider:** names, dropdowns, checkboxes and switches; the current age in years and
months; and the end age, which only sets the length of the chart.

## Rules

### Calculation

The scenario run replaces every entered value that has a scenario value, all at once, and
reruns the deterministic forecast for the whole horizon (`uncertainty.scenario_total`).
It returns the total of every month. Values derived from an input follow its scenario
value: the pension growth per working year follows the scenario income and salary
increase, and a part-time income follows the scenario inflation rate.

- **The forecast is unchanged.** `forecast_wealth` validates the scenario values but
  never uses them; its frame has the same columns and values with or without them. The
  table, the CSV export and the CLI show the forecast alone.
- **No scenario without an effect.** If no scenario value differs from its entered value
  (or only on an inactive asset), there is no scenario run and nothing is shown.
- **A scenario value is fixed.** It stays when its input is edited, until it is reset.
  Moving a slider back to the entered value removes the scenario value.
- **Type changes.** A row that gets another type loses all its scenario values.
- **Retirement finder.** The search for the earliest retirement age ignores the scenario
  value of the retirement age, and the search for the highest withdrawal ignores that of
  the monthly withdrawal ([retirement-finder.md](retirement-finder.md)).

The scenario is a what-if within the user's own settings. It is not a confidence
interval and says nothing about how likely a result is.

### Slider ranges

Every position of a slider is a valid input, given the scenario values of the others.

| Kind | Positions |
|---|---|
| Age with legal limits | Whole years within the limits: state pension start 63 to 67, depot payout start 65 to 70 (`config.json`) |
| Other age | Whole years, entered ± 10. Not above the end age for the retirement age, not below the legal minimum for the depot payout end (`config.json`), and a part-time income or a monthly bAV payout ends after it starts |
| Number of children | Whole numbers from 0 to entered + 3 |
| Percentage | Entered ± 5 points in steps of 0.1, within the limits of the input (for example no negative debt interest) |
| Share | The whole allowed range: one-time payment 0 to the legal maximum (`config.json`) in steps of 1 |
| Amount | 0 to 2 × entered. The step is entered / 20, rounded to 1, 2 or 5 × 10ⁿ, counted from the entered value. Capped at legal maxima (depot contribution), unrealized gains stay at or below the current value, and an investment payment stays above the first month's interest |

- The entered value is always a position. An empty input with a default (annual gain)
  uses the default. An empty input without one (Kindergeld end age) has a disabled
  slider, and so has an amount of 0.
- A scenario value outside the ± window (after the input was edited, or from an older
  state) widens the range to include it.
- A scenario value that breaks a legal or cross-field limit after another input changed
  is moved to the nearest valid value, and the slider shows it.

### Display in the web app

**Layout.** Inside the input panels, each numerical input is one row of two columns: the
input on the left, its slider on the right. Inputs without a slider span both columns;
two that belong together (the current age in years and months, the end age and the
currency) share one row. Names, dropdowns, checkboxes, switches and notes span both
columns too. Below 560px the slider stands under its input.

**Sliders.** The scenario value stands above the slider, for example `Scenario: 68` or
`Scenario: 9.0%`, and follows the slider while it is dragged and the input while it is
typed. The bubble on the thumb shows the same value. The forecast
runs again when the slider is released, not while it moves, with the value at the
release. The slider has no fill, only a button labelled `Reset` at the position of the
entered value: one click, tap, Enter or Space removes the scenario value and runs the
forecast as a release does. Each slider has an accessible name made of the label of its
input and the word "scenario", and each button one that says it resets the scenario
value of that input.

**Reset of a tile.** Every tile with sliders (Profile, State pension and each asset) has a
small `Reset scenario` button: in the header of the Profile and State pension tiles, at
the bottom right of each asset tile. One click removes all scenario values of
that tile, and only of that tile, puts its sliders on the entered values, runs the
forecast once and saves. The entered values stay. The button is disabled while the tile
has no scenario value, and its accessible name names the tile. The button that resets
all inputs stays as it is.

**Area of the total.** While there is a scenario, a transparent area in the color of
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

In today's money ([web-ui.md](web-ui.md)) the forecast total is divided by the price level
of the entered inflation rate and the scenario total by that of the scenario inflation
rate, so each is what the money buys in its own case.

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

- **Rejected: a relative factor per slider (value × (1 + s)).** It means nothing for an
  age and cannot move a value of 0, such as the default contribution adaption.
- **Rejected: a factor for amounts and rates, and picked values only for ages.** Two
  kinds of slider, and percentages at 0 stay stuck.
- **Rejected: sliders for the current age and the end age.** The current age is a fact,
  and another one, like another end age, would give the two totals different timelines.
- **Rejected: a lower and an upper bound per rate, with a worst and a best case.** Two
  inputs per rate made the panels long, and the cases mixed every rate at its
  unfavourable end. One slider gives one scenario that the user sets directly.
- **Rejected: formatting the bubble in the browser.** It would repeat the scenario rules
  and their rounding in JavaScript.
- **Rejected: a separate reset button.** The button under the slider marks the target
  already and needs no extra space.
- **Rejected: the number 0 as the button text.** It does not say that a click resets the
  slider.
- **Rejected: an empty slider cell next to an input without a slider.** The current age
  in years and months then shared half a row, and their labels were cut off.
- **Rejected: the `Reset scenario` button in the header of an asset tile.** That row
  already holds the toggle, the name, the type and the delete button, and on a phone
  there is no room for a fourth control.
- **Rejected: a scenario rate below -100% reported by the engine as a UI error.** The
  slider positions never break a limit; the engine still refuses such a value from a
  hand-edited state (SCEN-04).
- **Rejected: a scenario line for every series.** The chart would have twice as many
  lines; only the total gets the area.
- **Rejected: converting saved lower and upper bounds.** A pair of bounds has no single
  value; saved bounds are dropped.

## Requirements

- **SCEN-01** Every input in the slider table has a slider, without a scenario value by
  default, with an accessible name. The scenario value stands next to the slider and
  follows the slider and the input while they change. The forecast runs again when the
  slider is released. Scenario values are saved, loaded and reset with the other inputs.
  Inputs without a slider are exactly those listed as such.
- **SCEN-02** The scenario run uses every scenario value at once. For one ETF without
  taxes or withdrawals, 6% with a scenario value of 9% gives a total that matches
  compound interest at 9%. Derived values follow their scenario inputs, and the values of
  an inactive asset have no effect. If no scenario value differs from its entered value,
  there is no scenario.
- **SCEN-03** With sliders moved, the forecast frame, the table, the CSV, the CLI and
  every line keep their values and colors. Only the total gets an area between the
  forecast total and the scenario total, month by month between the lower and the higher
  of the two, in the color of the total line in both schemes, behind the lines. It
  disappears and returns with the legend entry of the total (also across a scheme change
  and a forecast update) and works on the log axis and with a negative total. The tooltip
  and the summary name the scenario total. Without a scenario the chart options are the
  same as without sliders.
- **SCEN-04** A scenario value that is not a number or breaks the validation of its
  input is refused by the engine with a message that names the asset or field. Inactive
  assets are not checked.
- **SCEN-05** States and profiles saved with a relative slider `s` load with the scenario
  value `rate × (1 + s)`, and with the same scenario total. States with the earlier lower
  and upper bounds load without scenario values and with an unchanged forecast. A row
  that changes type loses its scenario values.
- **SCEN-06** The thumb bubble of a slider shows the scenario value formatted as the text
  above the slider: while dragging, after the input changes, after a reset and after
  inputs are loaded or reset. A disabled slider has no bubble. The bubble is not cut off
  at either end.
- **SCEN-07** One click or tap on the Reset button below a slider, or Enter or Space on
  it, removes the scenario value, puts the slider on the entered value, runs the forecast
  again and saves. The button shows a pointer cursor and has a translated label, tooltip
  and accessible name; the name contains the label.
- **SCEN-08** Slider positions follow the range table: the entered value is always a
  position, ages and counts are whole numbers, legal and cross-field limits are never
  exceeded (also after another value changes), and each position gives a forecast without
  a validation error.
- **SCEN-09** Each numerical input and its slider share a row, input left and slider
  right; below 560px the slider stands under its input. Other widgets span both columns.
- **SCEN-10** The retirement finder's scenario answers use every scenario value except
  that of the value being searched.
- **SCEN-11** Each tile with sliders has a `Reset scenario` button with a translated
  label and an accessible name that names the tile. One click removes every scenario
  value of that tile and of no other, keeps the entered values, puts the sliders on the
  entered values, runs the forecast once and saves. The button is disabled while the
  tile has no scenario value.
- **SCEN-12** In today's money the area, the tooltip and the summary line divide the
  scenario total by the price level of the scenario inflation rate, and the forecast total
  by that of the entered one.
