"""Pure presentation helpers for "Who pays for my living costs?".

Shapes the frames of :mod:`finev.cashflow` into chart options and rows of
text, without a NiceGUI dependency. The rules are in
``docs/specs/cashflow.md``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import pandas as pd

from finev.cashflow import (
    ASSET_SOURCES,
    INCOME_SOURCES,
    NEEDS,
    RECONCILIATION_SIGNS,
    SOURCES,
)
from finev.ui_view import format_currency

Translate = Callable[[str], str]

#: Amounts below this do not count: a source below it does not occur, and a
#: smaller difference of the check is a rounding error.
SMALLEST_AMOUNT = 0.01
#: Rounding error allowed per unit of wealth: floats hold about 16 digits,
#: and a year adds up many of them.
_RELATIVE_TOLERANCE = 1e-9

#: Color token of each source (``static/theme.css``). A color belongs to its
#: source for good, so it never depends on which other sources occur.
#: Neighbors in the stack have colors that color-blind readers can tell apart,
#: except the depot payout below Cash: ochre and green look alike with a
#: red-green weakness. The border between the bars and the tooltip, which lists
#: the sources in the order of the stack, separate these two.
SOURCE_COLOR_TOKENS = {
    "state_pension": "--series-7",
    "vbl_pension": "--series-8",
    "bav_payout": "--series-1",
    "part_time_income": "--series-2",
    "inheritance": "--series-3",
    "depot_payout": "--series-4",
    "from_etf": "--series-5",
    "from_cash": "--series-6",
    "borrowed": "--borrowed",
}
#: What a one-time payment can be used for, in the order it is shown.
PAYMENT_USES = ("repaid", "to_etf", "to_cash", "living_costs", "uninvested")
#: Sources drawn with stripes: borrowed money must not be told apart by its
#: color alone.
_STRIPED = ("borrowed",)


@dataclass(frozen=True)
class SumRow:
    """One line of a calculation.

    Attributes:
        label: What the amount is.
        amount: The amount as shown, with its sign and the currency.
        kind: ``"item"``, ``"part"`` (a part of the sum above it) or
            ``"total"``.
    """

    label: str
    amount: str
    kind: str = "item"


@dataclass(frozen=True)
class Reconciliation:
    """The reconciliation of one year as shown on the page.

    Attributes:
        rows: From the opening to the closing wealth.
        check: The result of the check with its difference.
        ok: Whether the components explain the whole change.
    """

    rows: list[SumRow]
    check: str
    ok: bool


@dataclass(frozen=True)
class PaymentView:
    """One one-time payment as shown on the page.

    Attributes:
        name: Name of the asset that pays.
        rows: From the amount before tax to its uses.
        note: What the tax is, and what the contributions are. Empty for an
            inheritance without tax.
    """

    name: str
    rows: list[SumRow]
    note: str


def _round(value: float) -> int:
    """Round half up, so that equal fractions always round the same way."""
    return math.floor(_without_noise(value) + 0.5)


def _without_noise(value: float) -> float:
    """Drop float noise, which could push a value below a rounding limit."""
    return round(value, 6)


def round_to_sum(values: Mapping[str, float], total: int) -> dict[str, int]:
    """Round values to whole numbers that add up to a rounded total.

    Rounding each value on its own can miss the total by a few units. Here
    the values with the largest fractions are rounded up until the sum fits
    (largest remainder method), so each result is less than one unit off.

    Args:
        values: The exact values; their sum rounds to ``total``, or misses it
            by less than one.
        total: The sum of the results.

    Returns:
        The whole numbers by key. A value of zero stays zero.
    """
    values = {key: _without_noise(value) for key, value in values.items()}
    rounded = {key: math.floor(value) for key, value in values.items()}
    missing = total - sum(rounded.values())
    by_fraction = sorted(
        (key for key, value in values.items() if value != 0),
        key=lambda key: rounded[key] - values[key],
    )
    for key in by_fraction[: max(missing, 0)]:
        rounded[key] += 1
    return rounded


def _year(frame: pd.DataFrame, age: int) -> pd.Series:
    """Return the row of one year of age."""
    return frame.loc[[age]].iloc[0]


def _without_dust(values: pd.Series) -> dict[str, float]:
    """Return the amounts by name, with rounding errors set to zero."""
    return {
        str(key): float(value) if abs(value) >= SMALLEST_AMOUNT else 0.0
        for key, value in values.items()
    }


def _shown_sources(year: pd.Series) -> tuple[int, dict[str, int]]:
    """Return the need and its sources in whole units that add up."""
    need = _round(float(year["need"]))
    return need, round_to_sum(_without_dust(year[list(SOURCES)]), need)


def has_living_costs(funding: pd.DataFrame) -> bool:
    """Return whether there is anything to show in the chart.

    Args:
        funding: Yearly frame of :func:`finev.cashflow.yearly_funding`.

    Returns:
        Whether a retirement month needs money, for the withdrawal or for
        the charges on its income.
    """
    return bool((funding["need"] >= SMALLEST_AMOUNT).any())


def age_label(age: int, months: int, translate: Translate) -> str:
    """Return the name of a year of age, with its months if not twelve."""
    if months == 12:
        return translate("cashflow.age").format(age=age)
    key = "cashflow.age_month" if months == 1 else "cashflow.age_months"
    return translate(key).format(age=age, months=months)


def funding_chart_options(
    funding: pd.DataFrame, currency: str, translate: Translate
) -> dict[str, Any]:
    """Build the chart of who pays for the living costs in each year.

    ``static/frame.js`` replaces every ``colorToken`` by the color of the
    active scheme and builds the tooltip.

    Args:
        funding: Yearly frame of :func:`finev.cashflow.yearly_funding`.
        currency: Currency of the amounts.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The ECharts options: one stacked bar per year with a series for each
        source that occurs, the need as a line and the net withdrawal as a
        second one.
    """
    ages = [int(age) for age in funding.index]
    shown = [_shown_sources(year) for _, year in funding.iterrows()]
    occurring = [
        source
        for source in SOURCES
        if any(sources[source] for _, sources in shown)
    ]
    titles = [
        age_label(age, int(months), translate)
        for age, months in zip(ages, funding["months"], strict=True)
    ]
    bars: list[dict[str, Any]] = [
        {
            "name": translate(f"cashflow.{source}"),
            "type": "bar",
            "stack": "sources",
            # No bar for zero, or its border would draw a line.
            "data": [sources[source] or None for _, sources in shown],
            "barCategoryGap": "20%",
            "colorToken": SOURCE_COLOR_TOKENS[source],
            "itemStyle": {
                "borderWidth": 1,
                **(
                    {
                        "decal": {
                            "symbol": "rect",
                            "dashArrayX": [1, 0],
                            "dashArrayY": [3, 4],
                            "rotation": -math.pi / 4,
                        }
                    }
                    if source in _STRIPED
                    else {}
                ),
            },
        }
        for source in occurring
    ]

    def line(key: str, data: list[int], token: str, style: str) -> Any:
        return {
            "name": translate(f"cashflow.{key}"),
            "type": "line",
            "data": data,
            "colorToken": token,
            # One year is a point, not a line.
            "showSymbol": len(shown) == 1,
            "symbol": "circle",
            "symbolSize": 8,
            "lineStyle": {"width": 2, "type": style},
            "z": 3,
        }

    # The tooltip lists the series from last to first.
    lines = [
        line(
            "target",
            [_round(value) for value in funding["target"].tolist()],
            "--ink-muted",
            "dashed",
        ),
        line("total_need", [need for need, _ in shown], "--ink", "solid"),
    ]
    return {
        "tooltip": {
            "trigger": "axis",
            "confine": True,
            ":formatter": (
                f"fevSourceTooltip({json.dumps(titles)}, "
                f"{json.dumps(currency)})"
            ),
        },
        "legend": {
            "top": 0,
            "type": "scroll",
            "itemWidth": 14,
            # The lines first, so that they are never on a later page.
            "data": [
                *(one["name"] for one in reversed(lines)),
                *(bar["name"] for bar in bars),
            ],
        },
        "grid": {
            "top": 40,
            "left": 8,
            "right": 8,
            "bottom": 8,
            "containLabel": True,
        },
        "xAxis": {"type": "category", "data": [str(age) for age in ages]},
        "yAxis": {"type": "value"},
        "series": [*bars, *lines],
    }


def _signed_amount(value: int, currency: str) -> str:
    """Return an amount with a plus or minus sign; zero has none."""
    text = format_currency(abs(value), currency)
    if value == 0:
        return text
    return f"{'+' if value > 0 else '-'}{text}"


def _plain_amount(value: int, currency: str) -> str:
    """Return an amount with a sign only if it is negative."""
    return (
        _signed_amount(value, currency)
        if value < 0
        else format_currency(value, currency)
    )


def breakdown_rows(
    funding: pd.DataFrame, age: int, currency: str, translate: Translate
) -> list[SumRow]:
    """Return the calculation of one year as monthly averages.

    Args:
        funding: Yearly frame of :func:`finev.cashflow.yearly_funding`.
        age: The chosen year of age.
        currency: Currency of the amounts.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The net withdrawal, the income tax, the insurance and the tax on the
        ETF sale add up to the need. Less each gross income, it equals what
        the assets pay, which is split into its parts. The shown numbers add
        up exactly. Without a retirement month in that year the list is empty.
    """
    if age not in funding.index:
        return []
    year = _year(funding, age)
    need, sources = _shown_sources(year)
    needs = round_to_sum(_without_dust(year[list(NEEDS)]), need)

    def t(key: str) -> str:
        return translate(f"cashflow.{key}")

    return [
        SumRow(t("target"), format_currency(needs["target"], currency)),
        *(
            SumRow(t(charge), _signed_amount(needs[charge], currency))
            for charge in NEEDS[1:]
            if needs[charge]
        ),
        SumRow(t("total_need"), format_currency(need, currency), "total"),
        *(
            SumRow(t(source), _signed_amount(-sources[source], currency))
            for source in INCOME_SOURCES
            if sources[source]
        ),
        SumRow(
            t("from_assets"),
            format_currency(
                sum(sources[source] for source in ASSET_SOURCES), currency
            ),
            "total",
        ),
        *(
            SumRow(
                t(source), format_currency(sources[source], currency), "part"
            )
            for source in ASSET_SOURCES
            if sources[source]
        ),
    ]


def breakdown_extras(
    funding: pd.DataFrame, age: int, currency: str, translate: Translate
) -> list[SumRow]:
    """Return what happens next to the calculation of one year.

    Args:
        funding: Yearly frame of :func:`finev.cashflow.yearly_funding`.
        age: The chosen year of age.
        currency: Currency of the amounts.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The rate of the income tax, what became of the surplus income, and
        the tax on the interest of Cash; only what occurs.
    """
    if age not in funding.index:
        return []
    year = _year(funding, age)
    amounts = _without_dust(
        year[
            [
                "surplus_invested",
                "surplus_repaid",
                "uninvested_income",
                "interest_tax",
            ]
        ]
    )
    rows = [
        SumRow(
            translate(f"cashflow.{name}"),
            format_currency(_round(amount), currency),
        )
        for name, amount in amounts.items()
        if amount
    ]
    if year["gross_income"] >= SMALLEST_AMOUNT:
        rate = f"{year['tax_rate']:.1%}"
        rows.insert(0, SumRow(translate("cashflow.tax_rate"), rate))
    return rows


def payment_views(
    payments: pd.DataFrame, age: int, currency: str, translate: Translate
) -> list[PaymentView]:
    """Return the calculation of each one-time payment of a year.

    Args:
        payments: The payments of :func:`finev.forecast.explain_forecast`.
        age: The chosen year of age.
        currency: Currency of the amounts.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        One entry per payment, in the order they arrive: the amount before
        tax, the tax, the amount after tax and its uses, only what occurs.
        The full amounts are shown, and the shown numbers add up exactly.
    """

    def t(key: str) -> str:
        return translate(f"cashflow.one_time_{key}")

    views = []
    for _, payment in payments[payments["age_years"] == age].iterrows():
        gross, tax = float(payment["gross"]), float(payment["tax"])
        if gross < SMALLEST_AMOUNT:
            continue
        net = _round(gross - tax)
        before = round_to_sum({"gross": gross, "tax": -tax}, net)
        uses = round_to_sum(_without_dust(payment[list(PAYMENT_USES)]), net)
        rows = [
            SumRow(t("gross"), format_currency(before["gross"], currency)),
            *(
                [SumRow(t("tax"), _signed_amount(before["tax"], currency))]
                if before["tax"]
                else []
            ),
            SumRow(t("net"), format_currency(net, currency), "total"),
            *(
                SumRow(t(use), format_currency(uses[use], currency), "part")
                for use in PAYMENT_USES
                if uses[use]
            ),
        ]
        inherited = payment["source"] == "inheritance"
        notes = []
        if before["tax"]:
            notes.append(t("tax_inheritance" if inherited else "tax_payout"))
        if not inherited:
            notes.append(t(f"note_{payment['source']}"))
        views.append(PaymentView(str(payment["name"]), rows, " ".join(notes)))
    return views


def reconciliation_view(
    yearly: pd.DataFrame,
    age: int,
    end_month: int,
    currency: str,
    translate: Translate,
) -> Reconciliation:
    """Return how the wealth of one year changes from its start to its end.

    Args:
        yearly: Frame of :func:`finev.cashflow.yearly_reconciliation`.
        age: The chosen year of age.
        end_month: Month in that year of the closing wealth (0 to 11).
        currency: Currency of the amounts.
        translate: Translator mapping a catalog key to its localized text.

    Returns:
        The opening wealth, every component that occurs and the closing
        wealth. The check uses the exact amounts. If it holds, the shown
        numbers add up exactly, too.
    """
    year = _year(yearly, age)
    opening, closing = float(year["opening"]), float(year["closing"])
    # Lost income never reaches the total, so it is checked on its own. The
    # larger error is shown, because a sum could hide two that cancel out.
    difference = max(
        float(year["difference"]), float(year["lost_income"]), key=abs
    )
    components = _without_dust(year[list(RECONCILIATION_SIGNS)])
    largest = max(
        abs(opening), abs(closing), *(abs(v) for v in components.values())
    )
    ok = abs(difference) < max(SMALLEST_AMOUNT, largest * _RELATIVE_TOLERANCE)
    shown = (
        round_to_sum(components, _round(closing) - _round(opening))
        if ok
        else {key: _round(value) for key, value in components.items()}
    )

    def wealth(key: str, age_months: int, amount: float) -> SumRow:
        return SumRow(
            translate(f"cashflow.{key}").format(
                years=age_months // 12, months=age_months % 12
            ),
            _plain_amount(_round(amount), currency),
            "total",
        )

    end = age * 12 + end_month
    rows = [
        wealth("opening", end - int(year["months"]), opening),
        *(
            SumRow(
                translate(f"cashflow.change_{key}"),
                _signed_amount(shown[key], currency),
            )
            for key in RECONCILIATION_SIGNS
            if shown[key]
        ),
        wealth("closing", end, closing),
    ]
    # An error below half a unit must not read as zero.
    amount = (
        format_currency(0, currency)
        if ok
        else f"{difference:,.2f} {currency}".strip()
    )
    return Reconciliation(
        rows=rows,
        check=translate(
            "cashflow.check_ok" if ok else "cashflow.check_failed"
        ).format(difference=amount),
        ok=ok,
    )
