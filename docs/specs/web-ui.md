# Web app

## Purpose

The NiceGUI page: layout, chart, theme, help, disclaimer, languages and CSV export.

## Rules

### Web app (NiceGUI)

`mise run app` launches `python -m finev.app`, which serves the page at `/` on the
first free port from 8081 (override with `WEALTH_APP_PORT`). It listens on
`127.0.0.1` only, so there is one URL and other devices on the network cannot reach
the app. The URL opens in the default browser, which on WSL is the Windows one;
`WEALTH_APP_OPEN_BROWSER=0` turns that off, for example in automated runs. The page
(`_WealthPage`) follows the page frame of the `claude_artifact_templates` design
system, with petrol in place of its indigo accent:

- **Top bar** (`ui.header`, 56px, always visible): the logo and a two-line title
  in the accent color on the left; **File**, **Export**, **About**, the
  **color-scheme toggle** and the **language toggle** on the right, as bordered
  secondary buttons. Below 560px the labeled actions show only their icon (with
  an `aria-label`), so the bar stays on one row.
- **Section rail** (220px, left): one link each for Profile, State pension,
  Assets, the forecast chart, the chart of the living costs and the yearly table. A link scrolls its section
  into view inside that section's own scroll frame and is marked with
  `aria-current`; scrolling a frame updates the mark. The link also moves keyboard
  focus to its section, so Tab continues there. Below 1360px the rail is a drawer
  behind a menu button: opening it focuses the current link; Escape (back to the
  button), a link, a click outside or tabbing out of it closes it.
- **Lab panel**: the input cards (Profile, State pension, Assets with an
  add/reset control and per-row editors) on the left, 460px wide, and the
  outputs on the right: the summary label with a **log-scale toggle**, the
  ECharts line chart and the yearly table, whose last column (the total) stays
  in view while the others scroll sideways. Between the two stands the chart of who pays
  for the living costs, with one year in detail
  ([cashflow.md](cashflow.md#display-in-the-web-app)). A shadow on its left edge marks
  columns hidden under it.
  The outputs are four cards that look like the input cards: the forecast chart, the
  chart of the living costs, the year in detail and the yearly table.
  Longer asset rows are split into groups: an Altersvorsorgedepot has the
  sub-headings "State subsidy" and "Payout phase", each with its own help icon,
  smaller than the panel titles and set apart by a hairline. A bAV has the sub-heading
  "Payout phase" ([bav.md](bav.md#rules)). A part-time income has only
  its start age, end age and gross monthly income
  ([part-time-income.md](part-time-income.md#inputs-and-defaults)). The profile card has the
  inputs for the tax ([income-tax.md](income-tax.md#inputs-and-defaults)): single or married,
  for a couple the yearly taxable income of the partner, and "I have children". There is no
  input for a tax rate anywhere.

The inputs and the outputs fill the height below the top bar and **scroll
independently**: each is its own scroll frame (`.fev-frame`), so a tall input
column (many asset rows) does not push the chart/table out of view and the page
never scrolls as a single block. Below 800px the two stack in one column and the
panel scrolls as a whole. The ECharts chart is pinned to its fixed 500px height
(`shrink-0`) so flexbox does not collapse it inside the scroll frame. A button
or control in the inputs keeps the scroll position of its frame, also when it
rebuilds the asset rows: the new rows replace the old ones in one step.

An **"In today's money" toggle** (a `ui.switch` next to the log-scale toggle, off by
default) divides every line of the forecast chart by the price level of its month: the
average inflation rate, compounded from the start of the forecast. The amount in the
summary line follows the toggle, and the line then says that it is in today's money. The
scenario total is divided by the price level of the scenario
([uncertainty.md](uncertainty.md)). The yearly table and the CSV export stay in the money
of each year. The choice is saved like the log scale (`chart_todays_money`); a state saved
before the toggle existed loads with it off. If an amount in today's money is too large to
show, after decades of strongly falling prices, a message says so and the outputs stay as
they were. The toggle is independent of the toggle of the
living costs ([cashflow.md](cashflow.md)).

A **log-scale toggle** (a `ui.switch` next to the summary label) switches the
capital (y) axis between a linear and a logarithmic scale live —
`set_log_scale` swaps the `yAxis` config (`ui_view.chart_y_axis`), re-runs the
forecast to rebuild the series, and persists the choice to the autosave cache
(`log_scale` key, restored via `ui_state.load_log_scale`) — all without a reload.
In log view the visible axis bottom stays at 1000 € (`LOG_SCALE_Y_AXIS_MIN_EUR`).
Independently, `ui_view.chart_series` **clamps** every value up to a 1 € minimum
(`LOG_SCALE_VALUE_FLOOR_EUR`) only so the logarithmic axis stays well-defined — a
log scale cannot represent values ≤ 0. Because the value floor (1 €) is far below
the axis bottom (1000 €), a falling series descends past the 1000 € gridline and
slides off the bottom of the chart on its own, instead of throwing on a
non-positive value. Text and number inputs commit on **Enter or blur** (leaving
the field) before re-running the forecast — typing never re-renders the outputs,
so the cursor is never thrown out of a field mid-edit (`ui._commit_on_enter`
wires both events; the bound value stays synced live, so any other action still
sees the latest text). Non-text controls
(type/strategy/active/relationship selects and checkboxes, add/remove, reset)
update immediately.

The browser tab uses a bundled SVG favicon (`src/finev/static/favicon.svg`, a
rising-trend arrow), loaded via `ui_view.favicon_svg()` and passed to `ui.run`.
The same artwork is rendered inline as the navbar logo and inside the About
window via `ui_view.inline_logo_svg()`, which rescales the icon's fixed root
dimensions to its container.

The navbar's **About** action opens a window showing the application version
(e.g. `v0.1.0`), sourced from `ui_view.version_label_text()` →
`greet.get_version()`, and the long disclaimer.

**Disclaimer**: a muted line between the summary row and the chart states that
the results are for information only, without guarantee and used at the user's
own risk. It is always shown and cannot be dismissed. Both texts live in
`finev.i18n` (`disclaimer.*`); the CSV export and the CLI do not carry them.

**Layout width and color scheme** default from `ui_config.json` via
`ui_config.get_ui_config()`. `MAX_WIDTH_PX` caps the centred content width (in pixels;
`0` means full width — the historical behaviour), applied as a `max-width` CSS
declaration on the content right of the section rail. `COLOR_SCHEME` is one of `auto` |
`light` | `dark` and is applied through `ui.dark_mode(...)`: `dark`/ `light` force a
fixed scheme, while `auto` defers to the operating system/browser preference (the
`prefers-color-scheme` media query), so the app follows the user's Windows/macOS/Linux
light-or-dark setting.

A navbar **color-scheme toggle** (an icon button, left of the language toggle)
lets the user cycle `auto → light → dark` live — `set_color_scheme` updates the
page's `ui.dark_mode` element without a reload, swaps the button icon, and
persists the choice to the cached state (alongside the language) so it survives a
reload; `ui_config.json` provides only the default.

**Theme.** `static/theme.css` (loaded by `ui_view.theme_css`, injected via
`ui.add_head_html`) defines the design tokens as CSS custom properties: neutral
surfaces, inks, borders, the petrol accent (`--brand`: `#0f766e` in light,
`#38b8ac` in dark) and the chart series colors. Raw colors appear only in its
token blocks. The dark values are set under Quasar's `body--dark` class, so
everything follows the active scheme, including auto-resolved dark. Quasar's own
`--q-primary` points at `--brand`, which moves inputs, switches and checkboxes to
petrol. Every ink and the accent keep a WCAG contrast of at least 4.5:1 on every
surface of both schemes (checked in `test_ui_theme.py`). The font stack names
Figtree first (used only where it is installed), then Roboto, which NiceGUI serves
locally; the app loads nothing from an external host. The Assets card is painted
with `--surface-well` and each asset tile with the brighter `--surface-raised`, so
that the parameters of one asset read as one block. The lab panel (`--surface-panel`) is
slightly darker than the cards in both schemes, so the cards of the inputs and of the
outputs stand out from it by their surface, a thin border and a faint shadow. The Assets
card is the exception: as a well, it is darker than the panel in light and has the same
color in dark. The yearly table has no frame of its own inside its card.

The two answers between the summary row and the chart are described in
[retirement-finder.md](retirement-finder.md#display-in-the-web-app). The sliders and the
shaded area of the scenario are described in
[uncertainty.md](uncertainty.md#display-in-the-web-app).

**Chart colors.** ECharts paints on a canvas and cannot read CSS variables, and
Python does not know the scheme `auto` resolves to. `static/frame.js` therefore
builds an ECharts theme from the active tokens in the browser and applies it with
`setTheme` once the chart exists and whenever `body--dark` changes; a theme, unlike
options, survives the option updates of a forecast run. Series hidden through the
legend stay hidden across a scheme change. Series take the eight
`--series-*` colors in column order; from the ninth on the colors repeat with a
dashed line (`ui_view.chart_series`). In the chart of the living costs a color belongs to
its source: the series names a token (`colorToken`), and the script puts in its color.
The same script drives the section rail.

Each input panel (Profile, State pension, Assets) carries a single **`?` help
icon** in its header instead of a tooltip per field. Resting on the icon reveals
a concise read-me describing that panel's parameters. The icon and its tooltip
are rendered by the `_panel_header(title, help_text)` helper in `ui.py` (a
`ui.icon` anchor, which — unlike an input — does not duplicate its DOM `id`, so
exactly one tooltip shows). The help text lives in the `finev.i18n` catalog under
`panel.*.help` keys, so both English and German are covered and `i18n` stays the
single source of user-facing strings. The tooltip uses a **1.5 s show delay**
(`ui._TOOLTIP_DELAY_MS`, applied once via the Quasar `Tooltip` class default
prop) so help appears only on a deliberate pause, not while sweeping across the
form, and is styled for readability — capped at `_HELP_MAX_WIDTH_CH` (40)
character widths so long text wraps to a narrow column, and set to
`_HELP_FONT_SIZE_PX` (16px, +2 over Quasar's default). The width cap is enforced
by an `!important` stylesheet rule (`_help_tip_css`, keyed on the
`finev-help-tip` class) because Quasar's tooltip position engine writes its own
inline `max-width` (95vw) that would otherwise override a plain inline style.

### Language toggle (i18n)

The navbar carries an **EN/DE** toggle that switches the user-facing UI between
**English** (the default) and **German**. All user-facing strings — navbar,
dialogs, card and field labels, the asset-row editors, the forecast table column
headers, the state-pension/forecast summary lines, and notifications — are
resolved through `finev.i18n`: a pure catalog keyed by `(language, key)` with a
lookup that falls back to English and then to the raw key, so a missing
translation degrades gracefully. The `_WealthPage` controller holds the active
language and a bound translator (`make_translator`). Switching language persists
the choice into the autosave cache (a top-level `language` key) and reloads the
page so every widget is rebuilt by the translator; the choice therefore survives
reloads. The default on first load (no cache) is English. Currency/number
formatting is **not** localized in this iteration (amounts remain
`1,234 EUR`-style); locale-aware number formatting is a possible follow-up.

### CSV export

The navbar's **Export** action recomputes the forecast for the current inputs
and downloads the **detailed** result as a CSV via the browser's download folder.
Unlike the on-screen table (a rounded, yearly-sampled view), the export is the
full engine output: one row per month and every computed column (`month_index`,
`age_years`, `age_months`, `net_cashflow`, `taxes`, `social_insurance`, the monthly `depot_subsidy` of
an Altersvorsorgedepot, the per-asset balances, and
`total`). The inputs are assembled once by `_WealthPage._build_forecast_inputs`
(shared with the live forecast), serialized by `ui_view.forecast_csv`, and named
by `ui_view.export_csv_filename` (a timestamped `wealth-forecast-…csv`). To keep
the file frugal, `forecast_csv` rounds the EURO-valued columns to whole-euro
integers (the `month_index`/`age_*` columns are already integers). Invalid
inputs surface as a negative notification and emit no download.

## Decisions

- **The app listens on `127.0.0.1` only.** A phone or another computer can no longer
  open it. Rejected: a host option, because nothing needs it.
- **NiceGUI's `show` opens the browser**, so there is no WSL-specific code. It relies
  on `xdg-open` and `wslview` there.
- **The free port is chosen before the server starts.** Rejected: retrying, because
  uvicorn exits on a port in use.
- **The outputs are cards on a tinted panel.** The panel is tinted behind both columns,
  so that the page stays one system. Rejected: only lines between the outputs, because
  they are hard to tell from the lines of the charts and tables; a tint only behind the
  outputs, because the two columns would look like two designs; an accent color per
  block, because colors belong to the series.
- **The age axis stays in view on laptops.** The rows of a card stand closer together to
  make up for its padding. Rejected: a lower chart.
- **The forecast chart has its own toggle for today's money.** Rejected: one toggle for
  both charts, because a control in one card would change another card that may be out of
  view; dividing the table too, because it would no longer match the CSV export.

## Requirements

- **UI-01** The web UI can be displayed in English (default) or German via a navbar
  language toggle. All user-facing text is resolved through the `finev.i18n` catalog
  with English→key fallback; the chosen language is persisted in the autosave cache and
  restored on reload.
- **UI-02** The web UI offers a section rail that brings each input panel, the chart and
  the table into view, and keeps every action and section reachable at any window width.
  The chart follows the active color scheme, including live toggles and OS changes under
  `auto`.
- **UI-03** The web UI shows a short disclaimer (information only, no financial, tax or
  legal advice, no guarantee, use at own risk) next to the forecast without a click or a
  confirmation, and a longer version in the About window, in the active language.
- **UI-04** The navbar offers an English/German toggle; English is the default with no
  cache. `i18n.translate` returns the language-specific string, falling back to English
  and then to the raw key for missing entries. Selecting a language persists it to the
  cache (`language` key) and reloads; an unchanged selection is a no-op.
- **UI-05** Clicking a rail link scrolls only the frame holding its section and marks
  the link; at 1280px, 900px and 390px every top-bar action is visible and every section
  reachable through the menu button. The chart's colors equal the active scheme's tokens
  after a toggle, an OS change under `auto` and a change of the series count. The page
  requests nothing from an external host.
- **UI-06** At 1600px and 390px the notice is visible in the results column, and it
  changes with the language toggle. The About window holds the long text in both
  languages.
- **UI-07** `mise run app` listens on `127.0.0.1` only, prints exactly one URL and opens
  that URL in the default browser, unless `WEALTH_APP_OPEN_BROWSER=0`. If no browser can
  be opened, the app still runs.
- **UI-08** If a port is in use, on `127.0.0.1` or on all addresses, the app takes the
  next free one, and the printed and opened URL is the one of the new instance. After 50
  ports in use it stops with an error.
- **UI-09** The profile card has the inputs for the tax. The partner's income is shown and
  used only for a couple. The labels of the withdrawal, in the profile and in the answers
  above the chart, say that it is a net amount, in English and German. No label or input is
  cut off at 390px. The estimate of the state pension says that it is gross.
- **UI-10** In both color schemes, at 390px, 1280px and 1920px, the forecast chart, the
  chart of the living costs, the year in detail and the yearly table each stand on their
  own card, with a heading, the surface and border of the input cards and at least 8px
  between them. The surface and the border differ from the panel behind the cards. The
  yearly table has no second frame. The forecast chart keeps its height of 500px and ends
  at most 800px below the top of a window 1280px wide.
- **UI-11** A toggle shows every line of the forecast chart and the amounts of the summary
  line in today's money, on both scales: each month divided by its price level. The first
  point stays the same, and with an inflation rate of 0 nothing changes. The summary line
  says when it is in today's money. The yearly table, the CSV export and the chart of the
  living costs do not change. The toggle is off by default, saved and restored, and older
  saved states load. Its label is translated and not cut off at 390px.
