"""Positions and texts of the scenario sliders, without NiceGUI.

Each slider picks the scenario value of one input from a list of positions.
Every position is a valid input, given the entered values and the scenario
values of the other inputs of the same tile. The rules are in
``docs/specs/uncertainty.md`` (slider ranges).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from finev.config import get_config
from finev.forecast import (
    STATE_PENSION_MAX_START_AGE,
    STATE_PENSION_MIN_START_AGE,
    annual_to_monthly_rate,
)
from finev.models import (
    DEFAULT_ANNUAL_GAIN_RATES,
    AssetType,
    BAVStrategy,
    InvestmentKind,
)

#: Lowest annual rate in percent that a rate input accepts.
_MIN_RATE_PCT = -99.9

#: Highest tax rate in percent; the engine rejects 100%.
_MAX_TAX_RATE_PCT = 99.0

#: Whole years an age slider reaches on either side of the entered age.
_AGE_WINDOW = 10

#: Points a percentage slider reaches on either side of the entered one.
_PERCENT_WINDOW = 5.0

#: Step of a percentage slider, in points.
_PERCENT_STEP = 0.1

#: Children a slider adds to the entered number at most.
_EXTRA_CHILDREN = 3

#: Steps an amount slider has between the entered value and 0.
_AMOUNT_STEPS = 20


class SliderKind(StrEnum):
    """How the positions of a slider are laid out."""

    LEGAL_AGE = "legal_age"
    AGE = "age"
    COUNT = "count"
    PERCENT = "percent"
    SHARE = "share"
    AMOUNT = "amount"


#: Kinds whose values are whole numbers.
_WHOLE_KINDS = frozenset(
    {SliderKind.LEGAL_AGE, SliderKind.AGE, SliderKind.COUNT}
)

type Values = Mapping[str, Any]
type Check = Callable[[float, Values], bool]


@dataclass(frozen=True)
class _Field:
    """One input with a slider.

    Attributes:
        kind: How the positions are laid out.
        check: Whether a value is valid, given the effective values of the
            other inputs of the tile.
        default: The value of an empty input, or ``None`` when an empty
            input disables the slider.
        unit: ``"currency"``, ``"%"`` or empty.
    """

    kind: SliderKind
    check: Check
    default: Callable[[Values], float] | None = None
    unit: str = ""


@dataclass(frozen=True)
class SliderRange:
    """The positions of one slider.

    Attributes:
        positions: The values of all positions, in ascending order.
        entered: Index of the entered value.
        value: Index of the scenario value, or of the entered value when
            there is none.
        disabled: Whether the slider cannot be moved.
    """

    positions: tuple[float, ...]
    entered: int
    value: int
    disabled: bool


def _any(_value: float, _values: Values) -> bool:
    return True


def _at_least(low: float) -> Check:
    return lambda value, _values: value >= low


def _between(low: float, high: float) -> Check:
    return lambda value, _values: low <= value <= high


def _number(value: Any) -> float | None:
    """Return a number of a row or ``None`` for an empty input."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except TypeError, ValueError:
        return None
    return number if math.isfinite(number) else None


def _type(values: Values) -> str:
    return str(values.get("type", ""))


def _first_interest(values: Values) -> float:
    """Return the first month's interest of a long-term investment."""
    amount = _number(values.get("investment_amount")) or 0.0
    rate = _number(values.get("investment_interest_rate_pct")) or 0.0
    return amount * annual_to_monthly_rate(rate / 100)


def _is_loan(values: Values) -> bool:
    return str(values.get("investment_kind")) == InvestmentKind.LONG_TERM.value


def _retirement_age_ok(value: float, values: Values) -> bool:
    end = _number(values.get("end_age"))
    return value >= 0 and (end is None or value <= end)


def _contribution_ok(value: float, values: Values) -> bool:
    if _type(values) != AssetType.ALTERSVORSORGEDEPOT.value:
        return value >= 0
    return 0 <= value * 12 <= get_config().avd.hoechsteinzahlung_euro


def _gains_ok(value: float, values: Values) -> bool:
    return 0 <= value <= (_number(values.get("current_value")) or 0.0)


def _investment_amount_ok(value: float, values: Values) -> bool:
    if value < 0:
        return False
    if not _is_loan(values) or value == 0:
        return True
    payment = _number(values.get("investment_monthly_payment")) or 0.0
    return payment > _first_interest({**values, "investment_amount": value})


def _investment_rate_ok(value: float, values: Values) -> bool:
    if value < 0:
        return False
    amount = _number(values.get("investment_amount")) or 0.0
    if not _is_loan(values) or amount == 0:
        return True
    payment = _number(values.get("investment_monthly_payment")) or 0.0
    return payment > _first_interest(
        {**values, "investment_interest_rate_pct": value}
    )


def _investment_payment_ok(value: float, values: Values) -> bool:
    amount = _number(values.get("investment_amount")) or 0.0
    if not _is_loan(values) or amount == 0:
        return value >= 0
    return value > _first_interest(values)


def _job_start_ok(value: float, values: Values) -> bool:
    end = _number(values.get("job_end_age"))
    return value >= 0 and (end is None or value < end)


def _job_end_ok(value: float, values: Values) -> bool:
    start = _number(values.get("job_start_age")) or 0.0
    return value > start


def _pays_monthly(values: Values) -> bool:
    return str(values.get("bav_strategy")) == BAVStrategy.MONTHLY.value


def _bav_start_ok(value: float, values: Values) -> bool:
    end = _number(values.get("bav_payout_end_age"))
    return value >= 0 and (
        not _pays_monthly(values) or end is None or value < end
    )


def _bav_end_ok(value: float, values: Values) -> bool:
    start = _number(values.get("bav_retirement_age")) or 0.0
    return value > start


def _payout_end_ok(value: float, _values: Values) -> bool:
    return value >= get_config().avd.auszahlungsplan_ende_min_alter


def _pension_start_ok(value: float, _values: Values) -> bool:
    return STATE_PENSION_MIN_START_AGE <= value <= STATE_PENSION_MAX_START_AGE


def _depot_start_ok(value: float, _values: Values) -> bool:
    rules = get_config().avd
    return (
        rules.auszahlungsbeginn_min_alter
        <= value
        <= rules.auszahlungsbeginn_max_alter
    )


def _lump_sum_ok(value: float, _values: Values) -> bool:
    return (
        0 <= value <= get_config().avd.teilkapitalauszahlung_max_anteil * 100
    )


def _gain_default(values: Values) -> float:
    try:
        return DEFAULT_ANNUAL_GAIN_RATES[AssetType(_type(values))] * 100
    except ValueError, KeyError:
        return 0.0


def _payout_tax_default(_values: Values) -> float:
    return get_config().avd.auszahlung_steuersatz * 100


def _lump_tax_default(_values: Values) -> float:
    return get_config().avd.teilkapitalauszahlung_steuersatz * 100


def _vbl_tax_default(_values: Values) -> float:
    return get_config().vbl.brutto_rente_steuersatz * 100


_AGE = SliderKind.AGE
_AMOUNT = SliderKind.AMOUNT
_PERCENT = SliderKind.PERCENT
_TAX = _between(0, _MAX_TAX_RATE_PCT)
_RATE = _at_least(_MIN_RATE_PCT)
_NOT_NEGATIVE = _at_least(0)

#: Every input with a slider, by its field name in the UI state.
_FIELDS: dict[str, _Field] = {
    # Profile
    "retirement_age": _Field(_AGE, _retirement_age_ok),
    "monthly_withdrawal": _Field(_AMOUNT, _NOT_NEGATIVE, unit="currency"),
    "average_inflation_rate_pct": _Field(_PERCENT, _RATE, unit="%"),
    "debt_interest_rate_pct": _Field(_PERCENT, _NOT_NEGATIVE, unit="%"),
    # State pension
    "state_pension_current_monthly_amount": _Field(
        _AMOUNT, _NOT_NEGATIVE, unit="currency"
    ),
    "annual_income": _Field(_AMOUNT, _NOT_NEGATIVE, unit="currency"),
    "annual_salary_growth_pct": _Field(_PERCENT, _RATE, unit="%"),
    "state_pension_start_age": _Field(SliderKind.LEGAL_AGE, _pension_start_ok),
    "state_pension_adjustment_rate_pct": _Field(_PERCENT, _RATE, unit="%"),
    # Assets with a balance
    "current_value": _Field(_AMOUNT, _NOT_NEGATIVE, unit="currency"),
    "annual_gain_rate_pct": _Field(_PERCENT, _RATE, _gain_default, "%"),
    "monthly_contribution": _Field(_AMOUNT, _contribution_ok, unit="currency"),
    "monthly_contribution_growth_pct": _Field(_PERCENT, _RATE, unit="%"),
    "unrealized_gains": _Field(_AMOUNT, _gains_ok, unit="currency"),
    "notgroschen_inflation_rate_pct": _Field(
        _PERCENT, _NOT_NEGATIVE, unit="%"
    ),
    "notgroschen_target": _Field(_AMOUNT, _NOT_NEGATIVE, unit="currency"),
    "bav_retirement_age": _Field(_AGE, _bav_start_ok),
    "bav_payout_end_age": _Field(_AGE, _bav_end_ok),
    # Altersvorsorgedepot
    "avd_children": _Field(SliderKind.COUNT, _NOT_NEGATIVE),
    "avd_child_benefit_end_age": _Field(_AGE, _NOT_NEGATIVE),
    "avd_marginal_tax_rate_pct": _Field(_PERCENT, _TAX, unit="%"),
    "avd_payout_start_age": _Field(SliderKind.LEGAL_AGE, _depot_start_ok),
    "avd_payout_end_age": _Field(_AGE, _payout_end_ok),
    "avd_lump_sum_ratio_pct": _Field(SliderKind.SHARE, _lump_sum_ok, unit="%"),
    "avd_payout_tax_rate_pct": _Field(
        _PERCENT, _TAX, _payout_tax_default, "%"
    ),
    "avd_lump_sum_tax_rate_pct": _Field(
        _PERCENT, _TAX, _lump_tax_default, "%"
    ),
    # Inheritance and investment
    "inheritance_gross_amount": _Field(
        _AMOUNT, _NOT_NEGATIVE, unit="currency"
    ),
    "inheritance_age": _Field(_AGE, _NOT_NEGATIVE),
    "investment_amount": _Field(
        _AMOUNT, _investment_amount_ok, unit="currency"
    ),
    "investment_age": _Field(_AGE, _NOT_NEGATIVE),
    "investment_interest_rate_pct": _Field(
        _PERCENT, _investment_rate_ok, unit="%"
    ),
    "investment_monthly_payment": _Field(
        _AMOUNT, _investment_payment_ok, unit="currency"
    ),
    # VBLklassik
    "vbl_points": _Field(_AMOUNT, _NOT_NEGATIVE),
    "vbl_monthly_pension": _Field(_AMOUNT, _NOT_NEGATIVE, unit="currency"),
    "vbl_start_age": _Field(_AGE, _NOT_NEGATIVE),
    "vbl_tax_rate_pct": _Field(_PERCENT, _TAX, _vbl_tax_default, "%"),
    # Part-time income
    "job_monthly_income": _Field(_AMOUNT, _NOT_NEGATIVE, unit="currency"),
    "job_start_age": _Field(_AGE, _job_start_ok),
    "job_end_age": _Field(_AGE, _job_end_ok),
}

#: Inputs with a slider in the profile tile.
PROFILE_FIELDS = (
    "retirement_age",
    "monthly_withdrawal",
    "average_inflation_rate_pct",
    "debt_interest_rate_pct",
)

#: Inputs with a slider in the state pension tile.
PENSION_FIELDS = (
    "state_pension_current_monthly_amount",
    "annual_income",
    "annual_salary_growth_pct",
    "state_pension_start_age",
    "state_pension_adjustment_rate_pct",
)

_BALANCE_FIELDS = (
    "current_value",
    "unrealized_gains",
    "annual_gain_rate_pct",
    "monthly_contribution",
    "monthly_contribution_growth_pct",
)


def has_slider(field: str) -> bool:
    """Return whether an input has a scenario slider.

    Args:
        field: Field name in the UI state.

    Returns:
        ``True`` for the inputs of the slider table.
    """
    return field in _FIELDS


def asset_fields(row: Values) -> tuple[str, ...]:
    """Return the inputs with a slider that an asset row shows.

    Args:
        row: The asset row.

    Returns:
        The field names, in the order of the tile.
    """
    asset_type = _type(row)
    if asset_type == AssetType.INHERITANCE.value:
        return ("inheritance_gross_amount", "inheritance_age")
    if asset_type == AssetType.INVESTMENT.value:
        if _is_loan(row):
            return (
                "investment_amount",
                "investment_age",
                "investment_interest_rate_pct",
                "investment_monthly_payment",
            )
        return ("investment_amount", "investment_age")
    if asset_type == AssetType.PART_TIME_INCOME.value:
        return ("job_start_age", "job_end_age", "job_monthly_income")
    if asset_type == AssetType.VBL_KLASSIK.value:
        earned = (
            "vbl_monthly_pension"
            if str(row.get("vbl_input_mode")) == "euro"
            else "vbl_points"
        )
        return (earned, "vbl_start_age", "vbl_tax_rate_pct")
    if asset_type == AssetType.ALTERSVORSORGEDEPOT.value:
        lump_sum = str(row.get("avd_payout_option")) == "lump_sum"
        return (
            "current_value",
            "monthly_contribution",
            "annual_gain_rate_pct",
            "monthly_contribution_growth_pct",
            "avd_children",
            "avd_child_benefit_end_age",
            "avd_marginal_tax_rate_pct",
            "avd_payout_start_age",
            "avd_payout_end_age",
            *(
                ("avd_lump_sum_ratio_pct", "avd_lump_sum_tax_rate_pct")
                if lump_sum
                else ()
            ),
            "avd_payout_tax_rate_pct",
        )
    fields: tuple[str, ...] = _BALANCE_FIELDS
    if asset_type == AssetType.CASH.value and row.get("notgroschen"):
        fields += ("notgroschen_target",)
        if row.get("notgroschen_keep_inflation"):
            fields += ("notgroschen_inflation_rate_pct",)
    if asset_type == AssetType.BAV.value:
        # The whole payout is taxed, so the gains make no difference.
        fields = tuple(f for f in fields if f != "unrealized_gains")
        fields += ("bav_retirement_age",)
        if _pays_monthly(row):
            fields += ("bav_payout_end_age",)
    return fields


def is_whole(field: str) -> bool:
    """Return whether the values of an input with a slider are whole.

    Args:
        field: Field name in the UI state.

    Returns:
        ``True`` for ages and the number of children.
    """
    return _FIELDS[field].kind in _WHOLE_KINDS


def entered_value(field: str, values: Values) -> float | None:
    """Return the entered value of an input as the slider sees it.

    Args:
        field: Field name in the UI state.
        values: The entered values of the tile.

    Returns:
        The entered value, the default of an empty input, or ``None`` when
        the slider is disabled for want of a value.
    """
    spec = _FIELDS[field]
    number = _number(values.get(field))
    if number is None:
        if spec.default is None:
            return None
        number = spec.default(values)
    if is_whole(field):
        return round(number)
    return number


def effective_values(values: Values, scenario: Values) -> dict[str, Any]:
    """Return the entered values with the scenario values in their place.

    Args:
        values: The entered values of the tile.
        scenario: The scenario values of the tile.

    Returns:
        A new dict.
    """
    return {**values, **scenario}


def _clean(value: float) -> float:
    """Round away the noise of adding steps."""
    return round(value, 9)


def _nice_step(entered: float) -> float:
    """Return entered / 20 rounded to 1, 2 or 5 times a power of ten."""
    raw = entered / _AMOUNT_STEPS
    power = 10 ** math.floor(math.log10(raw))
    mantissa = min((1, 2, 5, 10), key=lambda m: abs(raw / power - m))
    return float(mantissa * power)


def _window(field: str, entered: float) -> list[float]:
    """Return the positions of the slider before the limits."""
    kind = _FIELDS[field].kind
    if kind is SliderKind.LEGAL_AGE:
        if field == "state_pension_start_age":
            low = STATE_PENSION_MIN_START_AGE
            high = STATE_PENSION_MAX_START_AGE
        else:
            avd = get_config().avd
            low = avd.auszahlungsbeginn_min_alter
            high = avd.auszahlungsbeginn_max_alter
        return [float(age) for age in range(low, high + 1)]
    if kind is SliderKind.AGE:
        return [
            float(age)
            for age in range(
                int(entered) - _AGE_WINDOW, int(entered) + _AGE_WINDOW + 1
            )
        ]
    if kind is SliderKind.COUNT:
        return [float(n) for n in range(0, int(entered) + _EXTRA_CHILDREN + 1)]
    if kind is SliderKind.PERCENT:
        steps = round(_PERCENT_WINDOW / _PERCENT_STEP)
        return [
            _clean(entered + k * _PERCENT_STEP)
            for k in range(-steps, steps + 1)
        ]
    if kind is SliderKind.SHARE:
        top = get_config().avd.teilkapitalauszahlung_max_anteil * 100
        return [float(share) for share in range(0, int(top) + 1)]
    step = _nice_step(entered)
    below = math.floor(entered / step)
    return [
        0.0,
        *(_clean(entered + k * step) for k in range(-below, below + 1)),
        _clean(2 * entered),
    ]


def slider_range(field: str, values: Values, scenario: Values) -> SliderRange:
    """Return the positions of one slider.

    Args:
        field: Field name in the UI state.
        values: The entered values of the tile.
        scenario: The scenario values of the tile.

    Returns:
        The positions, with the entered value always among them and the
        scenario value added if it lies outside the window but is valid.
    """
    entered = entered_value(field, values)
    spec = _FIELDS[field]
    if entered is None or (spec.kind is SliderKind.AMOUNT and entered <= 0):
        shown = 0.0 if entered is None else float(entered)
        return SliderRange((shown,), 0, 0, True)
    others = effective_values(values, scenario)
    others.pop(field, None)
    valid = {
        value for value in _window(field, entered) if spec.check(value, others)
    }
    valid.add(float(entered))
    picked = _number(scenario.get(field))
    if picked is not None and spec.check(picked, others):
        valid.add(float(picked))
    positions = tuple(sorted(valid))
    current = float(entered) if picked is None else float(picked)
    if current not in valid:
        current = float(entered)
    return SliderRange(
        positions,
        positions.index(float(entered)),
        positions.index(current),
        len(positions) < 2,
    )


def scenario_entry(field: str, value: float, values: Values) -> Any:
    """Return the value to store for a slider position.

    Args:
        field: Field name in the UI state.
        value: The value of the position.
        values: The entered values of the tile.

    Returns:
        ``None`` when the value is the entered one (no scenario value),
        else the value, an ``int`` for ages and counts.
    """
    if value == entered_value(field, values):
        return None
    return int(value) if is_whole(field) else float(value)


def settle_scenario(
    fields: Iterable[str],
    values: Values,
    scenario: Values,
    keep: str | None = None,
) -> dict[str, Any]:
    """Make the scenario values of a tile valid again after an edit.

    A value that breaks a limit moves to the nearest valid position. A value
    equal to its entered value, or of a disabled slider, is dropped.

    Args:
        fields: The inputs with a slider that the tile shows; scenario
            values of other inputs are dropped.
        values: The entered values of the tile.
        scenario: The scenario values of the tile.
        keep: A field whose scenario value was just picked; the others give
            way to it.

    Returns:
        The new scenario values.
    """
    shown = list(fields)
    result = {key: value for key, value in scenario.items() if key in shown}
    order = [field for field in shown if field != keep]
    if keep in shown:
        order.append(keep)
    for _ in range(2):
        for field in order:
            if field not in result:
                continue
            picked = _number(result[field])
            span = slider_range(field, values, result)
            if span.disabled or picked is None:
                del result[field]
                continue
            others = effective_values(values, result)
            others.pop(field, None)
            if not _FIELDS[field].check(picked, others):
                target = picked
                picked = min(span.positions, key=lambda p: abs(p - target))
            entry = scenario_entry(field, picked, values)
            if entry is None:
                del result[field]
            else:
                result[field] = entry
    return result


def format_value(field: str, value: float, currency: str) -> str:
    """Format a slider value with its unit.

    Args:
        field: Field name in the UI state.
        value: The value.
        currency: The currency label of the profile.

    Returns:
        Text such as ``68``, ``9.0%`` or ``1,500 EUR``.
    """
    spec = _FIELDS[field]
    if spec.kind in _WHOLE_KINDS:
        return f"{int(value)}"
    if spec.kind in (SliderKind.PERCENT, SliderKind.SHARE):
        decimals = 1 if spec.kind is SliderKind.PERCENT else 0
        if round(value, decimals) != round(value, 2):
            decimals = 2
        return f"{value:.{decimals}f}%"
    text = f"{value:,.0f}" if value == round(value) else f"{value:,.2f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if spec.unit == "currency":
        return f"{text} {currency}".strip()
    return text
