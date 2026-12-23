"""Pure presentation helpers for the wealth forecast UI.

Formatting and chart/table shaping with no NiceGUI dependency, so they can be
unit-tested without rendering a page.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from importlib import resources
from typing import Any

import pandas as pd

from finev.altersvorsorge import (
    TaxSaving,
    child_benefit_runs,
    contribution_stop,
    first_capped_year,
    first_year_support,
    retires_before_payout,
)
from finev.cashflow import SOCIAL_INSURANCE_COLUMN, UNINVESTED_INCOME_COLUMN
from finev.config import get_config
from finev.forecast import DEPOT_SUBSIDY_COLUMN
from finev.greet import get_version
from finev.models import (
    NON_BALANCE_ASSET_TYPES,
    Asset,
    BAVStrategy,
    UserProfile,
)
from finev.retirement import (
    WITHDRAWAL_LIMIT,
    WITHDRAWAL_STEP,
    RetirementAnswers,
)


def _static_text(name: str) -> str:
    """Read a text file bundled in the package's ``static`` directory.

    Args:
        name: File name inside ``static/``.

    Returns:
        The file's contents.
    """
    return (
        resources.files("finev")
        .joinpath("static", name)
        .read_text(encoding="utf-8")
    )


def favicon_svg() -> str:
    """Load the application favicon as an inline SVG string.

    NiceGUI renders a raw SVG string (one starting with ``<svg``) as the page
    favicon, so the bundled asset is returned verbatim.

    Returns:
        The contents of ``static/favicon.svg`` shipped with the package.
    """
    return _static_text("favicon.svg")


# Matches a ``width``/``height`` attribute inside the opening ``<svg>`` tag only
# (``[^>]*?`` cannot cross the tag's closing ``>``), so inner attributes such as
# ``stroke-width`` are never touched.
_SVG_ROOT_WIDTH_RE = re.compile(r'(<svg\b[^>]*?\s)width="[^"]*"')
_SVG_ROOT_HEIGHT_RE = re.compile(r'(<svg\b[^>]*?\s)height="[^"]*"')


def inline_logo_svg() -> str:
    """Return the app logo SVG sized to fill its container.

    The bundled favicon hard-codes a 128px ``width``/``height``, which is right
    for a browser tab but oversizes the icon when it is embedded inline (e.g. as
    the navbar logo). This replaces those fixed root dimensions with ``100%`` so
    the SVG scales to whatever box the caller sizes it to via CSS classes.

    Returns:
        The favicon SVG with its root ``width``/``height`` set to ``100%``.
    """
    svg = favicon_svg()
    svg = _SVG_ROOT_WIDTH_RE.sub(r'\1width="100%"', svg, count=1)
    svg = _SVG_ROOT_HEIGHT_RE.sub(r'\1height="100%"', svg, count=1)
    return svg


def theme_css() -> str:
    """Return the global stylesheet: design tokens, page frame, widgets.

    The role tokens are redefined under Quasar's ``body--dark`` class (set by
    ``ui.dark_mode`` for both forced-dark and auto-resolved-dark), so the whole
    page follows the active scheme without Python knowing the OS preference.

    Returns:
        The contents of ``static/theme.css`` (no ``<style>`` tag).
    """
    return _static_text("theme.css")


def frame_js() -> str:
    """Return the browser script for the section rail and the chart colors.

    Returns:
        The contents of ``static/frame.js`` (no ``<script>`` tag).
    """
    return _static_text("frame.js")


def version_label_text() -> str:
    """Build the version label shown next to the page title.

    Returns:
        The installed package version prefixed with ``v`` (e.g. ``"v0.1.0"``).
    """
    return f"v{get_version()}"


def format_currency(value: float, currency: str) -> str:
    """Format a numeric value with a currency suffix.

    Args:
        value: Amount to format.
        currency: Currency code or symbol.

    Returns:
        Formatted currency string.
    """
    return f"{value:,.0f} {currency}".strip()


def bav_payout_note(
    asset: Asset, start_age_months: int, translate: Callable[[str], str]
) -> str:
    """Say what happens to a bAV payout that is already due.

    Args:
        asset: The bAV asset as built from its row.
        start_age_months: Current age in months.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The note, or an empty text while the payout lies ahead.
    """
    first_month = start_age_months + 1
    if asset.bav_retirement_age * 12 >= first_month:
        return ""
    if (
        asset.bav_strategy == BAVStrategy.MONTHLY
        and asset.bav_payout_end_age * 12 <= first_month
    ):
        return translate("asset.bav_note_ended")
    return translate("asset.bav_note_running")


def depot_text_values() -> dict[str, str]:
    """Return the configured figures that the Altersvorsorgedepot texts name.

    The catalog holds placeholders instead of numbers, so a changed rule in
    ``config.json`` also reaches the labels and help texts.

    Returns:
        Formatted values by placeholder name.
    """
    rules = get_config().avd
    return {
        "minimum": f"{rules.mindesteigenbeitrag_euro:,.0f}",
        "rate_1": f"{rules.grundzulage_stufe_1_satz * 100:.0f}",
        "tier_1": f"{rules.grundzulage_stufe_1_bis_euro:,.0f}",
        "rate_2": f"{rules.grundzulage_stufe_2_satz * 100:.0f}",
        "tier_2": f"{rules.gefoerderter_hoechstbeitrag_euro:,.0f}",
        "child": f"{rules.kinderzulage_max_euro:,.0f}",
        "bonus": f"{rules.berufseinsteigerbonus_euro:,.0f}",
        "bonus_age": f"{rules.berufseinsteigerbonus_unter_alter}",
        "cap": f"{rules.hoechsteinzahlung_euro:,.0f}",
        "lump_max": f"{rules.teilkapitalauszahlung_max_anteil * 100:.0f}",
        "start_min": f"{rules.auszahlungsbeginn_min_alter}",
        "start_max": f"{rules.auszahlungsbeginn_max_alter}",
        "end_min": f"{rules.auszahlungsplan_ende_min_alter}",
    }


def depot_subsidy_note(
    asset: Asset,
    start_age_months: int,
    retirement_age_months: int,
    tax_saving: TaxSaving,
    translate: Callable[[str], str],
) -> str:
    """Describe the state support an Altersvorsorgedepot row would receive.

    The figures come from the same rules as the forecast, so the note states
    what the forecast credits for its first contribution year. Only the tax
    refund can differ, if there is other income in that year.

    Args:
        asset: The depot asset as built from its row.
        start_age_months: Current age in months.
        retirement_age_months: Retirement age in months.
        tax_saving: Tax that a deduction saves in the first year (see
            :func:`finev.forecast.first_year_tax_saving`).
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        One sentence on the first contribution year, plus one each when the
        child allowance needs attention and when the annual contribution
        change reaches the contract maximum.
    """
    rules = get_config().avd
    cap = f"{rules.hoechsteinzahlung_euro:,.0f}"
    if asset.monthly_contribution * 12 > rules.hoechsteinzahlung_euro:
        return translate("asset.avd_note_too_high").format(cap=cap)
    if start_age_months + 1 >= contribution_stop(asset, retirement_age_months):
        return translate("asset.avd_note_no_contributions")
    paid, subsidy = first_year_support(
        asset, start_age_months, retirement_age_months, tax_saving, rules
    )
    refund = (
        translate("asset.avd_note_refund").format(
            refund=f"{subsidy.tax_refund:,.0f}"
        )
        if round(subsidy.tax_refund) > 0
        else translate("asset.avd_note_no_refund")
    )
    sentences = [
        translate("asset.avd_note").format(
            paid=f"{paid:,.0f}",
            allowance=f"{subsidy.paid_into_depot:,.0f}",
            refund=refund,
        )
    ]
    if asset.avd_children > 0:
        if asset.avd_child_benefit_end_age is None:
            sentences.append(translate("asset.avd_note_child_age_missing"))
        elif not child_benefit_runs(asset, start_age_months):
            sentences.append(translate("asset.avd_note_child_age_reached"))
    capped_year = first_capped_year(
        asset, start_age_months, retirement_age_months, rules
    )
    if capped_year is not None:
        sentences.append(
            translate("asset.avd_note_capped").format(
                cap=cap, year=capped_year
            )
        )
    return " ".join(sentences)


def depot_contribution_hint(
    asset: Asset,
    start_age_months: int,
    retirement_age_months: int,
    translate: Callable[[str], str],
) -> str:
    """Describe what the switch for paying in after retirement does.

    Args:
        asset: The depot asset as built from its row.
        start_age_months: Current age in months.
        retirement_age_months: Retirement age in months.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The effect of the current setting, or that it has none because
        retirement does not come before the payout start.
    """
    if not retires_before_payout(
        asset, start_age_months, retirement_age_months
    ):
        key = "asset.avd_contribute_note_unused"
    elif asset.avd_contribute_after_retirement:
        key = "asset.avd_contribute_note_on"
    elif start_age_months >= retirement_age_months:
        key = "asset.avd_contribute_note_off_retired"
    else:
        key = "asset.avd_contribute_note_off"
    return translate(key).format(
        retirement=retirement_age_months // 12,
        start=asset.avd_payout_start_age,
    )


# Logarithmic capital (y) axis behaviour.
#
# The visible axis bottom stays at 1000 € (``LOG_SCALE_Y_AXIS_MIN_EUR``). Series
# values are independently clamped up to a 1 € minimum (``LOG_SCALE_VALUE_FLOOR_EUR``)
# only so the log axis stays well-defined — a log scale cannot represent values
# <= 0. Because the value floor (1 €) is below the axis minimum (1000 €), a
# falling series descends past the 1000 € gridline and slides off the bottom of
# the chart on its own, rather than throwing on a non-positive value.
LOG_SCALE_Y_AXIS_MIN_EUR = 1000
LOG_SCALE_VALUE_FLOOR_EUR = 1


def chart_y_axis(log_scale: bool) -> dict[str, Any]:
    """Build the capital (y) axis config for the forecast plot.

    Args:
        log_scale: When ``True``, use a logarithmic scale whose visible lower
            bound is :data:`LOG_SCALE_Y_AXIS_MIN_EUR` euros (series falling below
            it leave the chart at the bottom); otherwise use a linear scale
            spanning the data.

    Returns:
        The ECharts ``yAxis`` configuration dictionary.
    """
    if log_scale:
        return {"type": "log", "min": LOG_SCALE_Y_AXIS_MIN_EUR}
    return {"type": "value"}


def chart_tooltip(has_scenario: bool = False) -> dict[str, Any]:
    """Build the tooltip config for the forecast plot.

    Args:
        has_scenario: Whether the total's entry also lists the scenario
            total. The wider tooltip is then kept inside the chart, because
            a narrow frame would cut it off.

    Returns:
        The ECharts ``tooltip`` configuration dictionary.
    """
    if has_scenario:
        return {"trigger": "axis", "confine": True}
    return {"trigger": "axis"}


def build_chart_options(log_scale: bool = False) -> dict[str, Any]:
    """Build default chart options for the forecast plot.

    Args:
        log_scale: When ``True``, render the capital (y) axis on a logarithmic
            scale (see :func:`chart_y_axis`); otherwise use a linear scale.

    Returns:
        Base chart configuration dictionary.
    """
    return {
        "tooltip": chart_tooltip(),
        "legend": {"top": 0},
        "xAxis": {"type": "category", "data": []},
        "yAxis": chart_y_axis(log_scale),
        "series": [],
    }


#: Columns that the yearly view adds up instead of sampling.
_YEARLY_SUMS = (
    "net_cashflow",
    "taxes",
    SOCIAL_INSURANCE_COLUMN,
    DEPOT_SUBSIDY_COLUMN,
    UNINVESTED_INCOME_COLUMN,
)


def yearly_display_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return a yearly-sampled DataFrame for presentation.

    Rows are sampled on **birthdays** (``age_months == 0``), not every twelfth
    month from the forecast start, so each row holds the balance at exactly the
    age it is labelled with. Sampling by month offset would shift every row by
    the start month-in-year (a forecast starting at 25y1m would label the 26y1m
    balance as "26"), making the displayed value independent of the start month.
    The forecast's first month is always kept so the view shows today's balance
    even when the forecast does not start on a birthday.

    The balances are those of the sampled month. Net cashflow, taxes, social
    insurance, the state subsidy of an Altersvorsorgedepot and the uninvested
    income are sums over
    the twelve months up to each row. The sampled month alone would show a
    one-time purchase as if it were paid every month, or miss the subsidy.

    Args:
        df: Monthly forecast frame.

    Returns:
        One row per birthday plus the start month, with a ``year_index`` column
        counting age-years since the first row; the input frame is returned
        unchanged when empty.
    """
    if df.empty:
        return df
    on_birthday = df["age_months"] == 0
    is_start = df["month_index"] == df["month_index"].min()
    yearly = df[on_birthday | is_start].copy()
    for column in _YEARLY_SUMS:
        if column in df:
            yearly[column] = df[column].rolling(12, min_periods=1).sum()
    start_age_years = int(yearly["age_years"].iloc[0])
    yearly["year_index"] = yearly["age_years"].astype(int) - start_age_years
    return yearly.reset_index(drop=True)


def asset_value_columns(assets: Iterable[Asset]) -> list[str]:
    """Return the value columns to plot/tabulate.

    Args:
        assets: Assets in the forecast.

    Returns:
        Per-asset balance column names (excluding the types that hold no
        running balance) followed by ``"total"``.
    """
    return [
        asset.name
        for asset in assets
        if asset.asset_type not in NON_BALANCE_ASSET_TYPES
    ] + ["total"]


def forecast_table_columns(
    value_columns: list[str],
    translate: Callable[[str], str] | None = None,
    *,
    has_social_insurance: bool = False,
    has_depot_subsidy: bool = False,
) -> list[dict[str, Any]]:
    """Build NiceGUI table column definitions for the yearly forecast.

    Args:
        value_columns: Per-asset and total balance column names.
        translate: Optional translator mapping a catalog key to its localized
            label (see :func:`finev.i18n.make_translator`). When ``None``, the
            fixed columns keep their English labels. Value columns are per-asset
            names and are never translated.
        has_social_insurance: Whether the forecast has the column with the
            contributions to social insurance.
        has_depot_subsidy: Whether the forecast has the yearly subsidy column
            of an Altersvorsorgedepot.

    Returns:
        Column definition dictionaries (fixed columns followed by value columns).
    """
    labels = {
        "table.year": "Year",
        "table.age": "Age",
        "table.net_cashflow": "Net Cashflow p.a.",
        "table.taxes": "Taxes p.a.",
        "table.social_insurance": "Social insurance p.a.",
        "table.depot_subsidy": "State subsidy p.a.",
    }
    if translate is not None:
        labels = {key: translate(key) for key in labels}
    columns: list[dict[str, Any]] = [
        {
            "name": "year_index",
            "label": labels["table.year"],
            "field": "year_index",
            "sortable": True,
        },
        {
            "name": "age",
            "label": labels["table.age"],
            "field": "age",
            "sortable": False,
        },
        {
            "name": "net_cashflow",
            "label": labels["table.net_cashflow"],
            "field": "net_cashflow",
            "sortable": True,
        },
        {
            "name": "taxes",
            "label": labels["table.taxes"],
            "field": "taxes",
            "sortable": True,
        },
    ]
    for column, key, shown in (
        (
            SOCIAL_INSURANCE_COLUMN,
            "table.social_insurance",
            has_social_insurance,
        ),
        (DEPOT_SUBSIDY_COLUMN, "table.depot_subsidy", has_depot_subsidy),
    ):
        if shown:
            columns.append(
                {
                    "name": column,
                    "label": labels[key],
                    "field": column,
                    "sortable": True,
                }
            )
    columns.extend(
        {"name": column, "label": column, "field": column, "sortable": True}
        for column in value_columns
    )
    return columns


def forecast_csv(df: pd.DataFrame) -> str:
    """Serialize the full monthly forecast frame to CSV text.

    Exports the detailed engine output (every month, all computed columns:
    ``month_index``, ``age_years``, ``age_months``, ``net_cashflow``,
    ``taxes``, ``social_insurance``, the monthly ``depot_subsidy`` of an
    Altersvorsorgedepot, the per-asset balances, and ``total``) rather than the
    yearly-sampled display frame, so the download holds the full backend detail.

    To keep the file frugal, the EURO-valued columns (the floating-point
    columns: ``net_cashflow``, ``taxes``, the per-asset balances, and
    ``total``) are rounded to whole euros and written as integers; the
    already-integer ``month_index``/``age_*`` columns are untouched.

    Args:
        df: Monthly forecast frame as returned by ``forecast_wealth``.

    Returns:
        CSV text with a header row and one row per month, without the pandas
        index column, EURO values rendered as integers.
    """
    rounded = df.copy()
    euro_columns = rounded.select_dtypes(include="float").columns
    rounded[euro_columns] = rounded[euro_columns].round(0).astype("int64")
    return rounded.to_csv(index=False)


def export_csv_filename(generated_at: datetime | None = None) -> str:
    """Build a timestamped filename for a forecast CSV export.

    The timestamp keeps successive downloads distinct in the browser's download
    folder without relying on its automatic ``(1)``/``(2)`` suffixing.

    Args:
        generated_at: Moment the export was produced; defaults to ``now()``.

    Returns:
        A filename such as ``wealth-forecast-20260606-153000.csv``.
    """
    moment = generated_at or datetime.now()
    return f"wealth-forecast-{moment:%Y%m%d-%H%M%S}.csv"


#: Number of ``--series-*`` colors in ``static/theme.css``.
SERIES_COLOR_COUNT = 8


def chart_series(
    frame: pd.DataFrame,
    value_columns: list[str],
    log_scale: bool = False,
) -> list[dict[str, Any]]:
    """Build ECharts line-series definitions for each value column.

    Args:
        frame: Display frame containing the value columns.
        value_columns: Column names to plot.
        log_scale: When ``True``, clamp every value up to a 1 € minimum
            (:data:`LOG_SCALE_VALUE_FLOOR_EUR`) so the log axis stays well-defined
            for non-positive values. The axis bottom is 1000 €, so values below
            it simply slide off the bottom of the chart.

    Returns:
        One smooth line-series definition per value column. Colors come from
        the browser-side theme (``static/frame.js``) in column order; once the
        palette repeats, the lines are dashed so no two series look the same.
    """

    def points(column: str) -> list[Any]:
        values = frame[column].tolist()
        if not log_scale:
            return values
        return [max(value, LOG_SCALE_VALUE_FLOOR_EUR) for value in values]

    return [
        {
            "name": column,
            "type": "line",
            "data": points(column),
            "smooth": True,
            "showSymbol": False,
            "symbol": "circle",
            "lineStyle": {
                "type": "solid" if index < SERIES_COLOR_COUNT else "dashed"
            },
        }
        for index, column in enumerate(value_columns)
    ]


def in_todays_money(amounts: pd.Series, price_level: pd.Series) -> pd.Series:
    """Return amounts in today's money.

    Args:
        amounts: Amounts in the money of their month.
        price_level: Price level of each month, with the same index.

    Returns:
        Each amount divided by its price level.

    Raises:
        OverflowError: If an amount is too large to show in whole euros,
            as after decades of strongly falling prices.
    """
    result = amounts / price_level
    # Also true for an amount that is not a number.
    if not (result.abs() < 2.0**63).all():
        raise OverflowError("An amount in today's money is too large.")
    return result


def yearly_in_todays_money(
    yearly: pd.DataFrame, columns: Iterable[str], price_level: pd.Series
) -> pd.DataFrame:
    """Return the yearly view with amounts in today's money.

    Args:
        yearly: Yearly view as returned by :func:`yearly_display_frame`.
        columns: Columns that hold amounts to convert.
        price_level: Price level of every month, indexed by ``month_index``.

    Returns:
        A copy of ``yearly`` with ``columns`` in today's money.

    Raises:
        OverflowError: If an amount is too large (:func:`in_todays_money`).
    """
    levels = price_level.loc[yearly["month_index"]].reset_index(drop=True)
    return yearly.assign(
        **{name: in_todays_money(yearly[name], levels) for name in columns}
    )


def yearly_scenario_band(
    total: pd.Series, scenario: pd.Series, yearly: pd.DataFrame
) -> pd.DataFrame:
    """Sample the area between the total and the scenario total.

    Args:
        total: Monthly total of the forecast.
        scenario: Monthly total of the scenario, with the same index.
        yearly: Yearly view as returned by :func:`yearly_display_frame`.

    Returns:
        One row per row of ``yearly``, in whole euros: ``lower`` and
        ``upper`` are the smaller and the larger of the two totals, since
        they may cross; ``scenario`` is the scenario total itself.
    """
    months = yearly["month_index"]
    both = pd.DataFrame(
        {"total": total.loc[months], "scenario": scenario.loc[months]}
    )
    band = pd.DataFrame(
        {
            "lower": both.min(axis="columns"),
            "upper": both.max(axis="columns"),
            "scenario": both["scenario"],
        }
    )
    return band.round(0).astype(int).reset_index(drop=True)


def add_scenario_band(
    series: list[dict[str, Any]],
    band: pd.DataFrame,
    translate: Callable[[str], str],
    log_scale: bool = False,
) -> list[dict[str, Any]]:
    """Add the shaded area between the total and the scenario total.

    The area is a custom series that ``static/frame.js`` draws as one shape.
    A stacked area would not do: it breaks on a log axis and where the lower
    edge is negative. The area shares the name of the total line, so ECharts
    gives both the same color and the same legend entry. It comes last, which
    keeps the colors of all lines; its ``z`` puts it behind them.

    Args:
        series: The line series, with the total last.
        band: Yearly ``lower``, ``upper`` and ``scenario`` totals, as
            returned by :func:`yearly_scenario_band`.
        translate: Translator mapping a catalog key to its localized text.
        log_scale: Whether to clamp the values like :func:`chart_series`.

    Returns:
        The series with the scenario total in the total's tooltip, plus the
        area.
    """
    edges = band[["lower", "upper"]]
    if log_scale:
        edges = edges.clip(lower=LOG_SCALE_VALUE_FLOOR_EUR)
    rows = edges.to_numpy().tolist()
    *others, total = series
    labels = [
        translate("chart.scenario").format(
            value=f"{value:,.0f}", scenario=f"{scenario:,.0f}"
        )
        for value, scenario in zip(
            total["data"], band["scenario"], strict=True
        )
    ]
    return [
        *others,
        total
        | {
            "tooltip": {
                ":valueFormatter": (
                    f"(value, index) => {json.dumps(labels)}[index]"
                )
            }
        },
        {
            "id": "total-scenario",
            "name": total["name"],
            "type": "custom",
            ":renderItem": "fevRenderRange",
            "encode": {"x": 0, "y": [1, 2]},
            "data": [[index, *row] for index, row in enumerate(rows)],
            "clip": True,
            "silent": True,
            "tooltip": {"show": False},
            "z": 1,
        },
    ]


@dataclass(frozen=True)
class RetirementTexts:
    """The texts of the two answers above the chart.

    Attributes:
        age: The earliest retirement age with the entered rates.
        age_scenario: Its scenario value with the difference, such as
            ``"/ 53 (+3)"``, or an empty string without a scenario.
        age_note: A warning that a later age fails, or an empty string.
        withdrawal: The highest monthly withdrawal with the entered rates.
        withdrawal_scenario: Its scenario value with the difference, or an
            empty string without a scenario.
    """

    age: str
    age_scenario: str
    age_note: str
    withdrawal: str
    withdrawal_scenario: str


def _signed(number: float, text: str) -> str:
    """Return ``text`` with the sign of ``number``; zero gets a plus-minus."""
    if number > 0:
        return f"+{text}"
    if number < 0:
        return f"-{text}"
    return f"\u00b1{text}"


def retirement_texts(
    answers: RetirementAnswers,
    profile: UserProfile,
    translate: Callable[[str], str],
) -> RetirementTexts:
    """Put the answers of the retirement search into words.

    Args:
        answers: The answers for the current inputs.
        profile: The profile the answers belong to.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The localized texts.
    """

    def age_text(age: int | None) -> str:
        if age is None:
            return translate("retire.no_age").format(end=profile.end_age)
        if age <= profile.current_age_years:
            return translate("retire.now").format(age=age)
        return str(age)

    def amount_text(amount: int) -> str:
        text = format_currency(amount or WITHDRAWAL_STEP, profile.currency)
        if amount == 0:
            return translate("retire.no_withdrawal").format(amount=text)
        if amount >= WITHDRAWAL_LIMIT:
            return translate("retire.no_limit").format(amount=text)
        return text

    def scenario_text(value: str, difference: str | None) -> str:
        if difference is None:
            return translate("retire.scenario").format(value=value)
        return translate("retire.scenario_difference").format(
            value=value, difference=difference
        )

    def age_scenario() -> str:
        entered, scenario = answers.age.entered, answers.age.scenario
        difference = None
        if entered is not None and scenario is not None:
            difference = _signed(
                scenario - entered, str(abs(scenario - entered))
            )
        return scenario_text(age_text(scenario), difference)

    def withdrawal_scenario(scenario: int) -> str:
        entered = answers.withdrawal.entered
        difference = None
        if all(0 < value < WITHDRAWAL_LIMIT for value in (entered, scenario)):
            difference = _signed(
                scenario - entered,
                format_currency(abs(scenario - entered), profile.currency),
            )
        return scenario_text(amount_text(scenario), difference)

    age, withdrawal = answers.age, answers.withdrawal
    has_scenario = answers.has_scenario and withdrawal.scenario is not None
    return RetirementTexts(
        age=age_text(age.entered),
        age_scenario=age_scenario() if has_scenario else "",
        age_note=(
            ""
            if age.fails_again_at is None
            else translate("retire.fails_again").format(age=age.fails_again_at)
        ),
        withdrawal=amount_text(withdrawal.entered),
        withdrawal_scenario=(
            withdrawal_scenario(withdrawal.scenario)
            if withdrawal.scenario is not None and has_scenario
            else ""
        ),
    )
