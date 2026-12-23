"""UI state: defaults, persistence, coercion, and row-to-model conversion.

Pure helpers backing the wealth forecast page. They have no NiceGUI dependency,
so the data handling can be unit-tested without rendering a page. The NiceGUI
layer (:mod:`finev.ui`) reads and writes the dictionaries these produce and
turns rows into :class:`~finev.models.Asset` instances via
:func:`asset_from_row`.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

from finev.config import get_config
from finev.i18n import normalize_language
from finev.models import (
    DEFAULT_ANNUAL_GAIN_RATES,
    DEFAULT_BAV_PAYOUT_END_AGE,
    DEFAULT_START_YEAR,
    Asset,
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    FilingStatus,
    InheritanceRelationship,
    InvestmentKind,
    StatePension,
    UserProfile,
    WithdrawalPlan,
)
from finev.net_pay import JobCircumstances, gross_monthly_pay
from finev.pension import estimate_monthly_growth_per_working_year
from finev.ui_config import ColorScheme
from finev.ui_scenario import has_slider, is_whole

#: Key of the scenario values in a row, the profile and the withdrawal state.
SCENARIO_FIELD = "scenario"

#: Relative slider of a gain rate in states saved before scenario values.
_OLD_GAIN_SLIDER = "annual_gain_rate_slider"

#: Lower bound (in percent) for an annual rate entered on an asset row. The
#: engine rejects any rate at or below -100%, so the UI clamps just above it.
MIN_ANNUAL_RATE_PCT = -99.9

#: Pre-filled rate for keeping a Notgroschen level in retirement, matching the
#: default inflation assumption in the profile panel, so ticking the box does
#: something sensible without further typing.
DEFAULT_NOTGROSCHEN_INFLATION_PCT = 2.0

#: Pre-filled loan terms for a new financed investment row: a typical German
#: mortgage rate and a round monthly payment, so the row is a starting point
#: rather than an immediately invalid plan.
DEFAULT_INVESTMENT_INTEREST_PCT = 3.0
DEFAULT_INVESTMENT_MONTHLY_PAYMENT = 1_000.0

#: Input fields of an Altersvorsorgedepot row with their defaults. An empty
#: Kindergeld end age counts the children in every contribution year; the row
#: note asks for the age in that case.
_DEPOT_ROW_DEFAULTS: dict[str, Any] = {
    "avd_children": 0,
    "avd_child_benefit_end_age": "",
    "avd_contribute_after_retirement": False,
    "avd_payout_option": DepotPayoutOption.MONTHLY.value,
    "avd_lump_sum_ratio_pct": 30.0,
    "avd_payout_start_age": 67,
    "avd_payout_end_age": 85,
}

#: Input fields of a part-time income row with their defaults.
_JOB_ROW_DEFAULTS: dict[str, Any] = {
    "job_start_age": 60,
    "job_end_age": 67,
    "job_gross_monthly_income": 0.0,
}

#: Field of a part-time income saved up to version 0.11: after taxes.
_OLD_NET_JOB_FIELD = "job_monthly_income"

#: Gross amount of the inheritance in the default scenario. Well inside the
#: 400 000 € Klasse-I Freibetrag for a child, so the starting example is
#: tax-free and the user sees the untaxed case before changing anything.
DEFAULT_INHERITANCE_AMOUNT = 100_000.0


def default_gain_pct(asset_type: AssetType) -> float:
    """Return the default annual gain percentage for an asset type."""
    return DEFAULT_ANNUAL_GAIN_RATES[asset_type] * 100


def default_asset_rows() -> list[dict[str, Any]]:
    """Return the default asset input rows for the UI.

    The starting scenario is a 30-year-old with an ETF savings plan, a
    protected cash buffer, an inheritance expected late in life, and one
    planned purchase, so a first-time user sees a working example of every
    kind of entry rather than an empty form.

    Returns:
        List of asset row dictionaries, each carrying the full row shape.
    """

    def row(**overrides: Any) -> dict[str, Any]:
        """Build one default row from the blank-row shape."""
        base = new_asset_row()
        base.update(overrides)
        return base

    return [
        row(
            name="ETF MSCI World",
            type=AssetType.ETF.value,
            current_value=100_000.0,
            monthly_contribution=500.0,
        ),
        row(
            name="Notgroschen",
            type=AssetType.CASH.value,
            current_value=15_000.0,
            annual_gain_rate_pct=default_gain_pct(AssetType.CASH),
            notgroschen=True,
            notgroschen_target=15_000.0,
        ),
        row(
            name="Inheritance",
            type=AssetType.INHERITANCE.value,
            inheritance_gross_amount=DEFAULT_INHERITANCE_AMOUNT,
            inheritance_age=70,
        ),
        row(
            name="Car",
            type=AssetType.INVESTMENT.value,
            investment_amount=50_000.0,
            investment_age=40,
        ),
    ]


def new_asset_row() -> dict[str, Any]:
    """Return a blank asset row with sensible defaults (for 'Add asset')."""
    return {
        "name": "New asset",
        "type": AssetType.ETF.value,
        "current_value": 0.0,
        "unrealized_gains": 0.0,
        "annual_gain_rate_pct": default_gain_pct(AssetType.ETF),
        "monthly_contribution": 0.0,
        "monthly_contribution_growth_pct": 0.0,
        "active": True,
        "notgroschen": False,
        "notgroschen_keep_inflation": False,
        "notgroschen_inflation_rate_pct": DEFAULT_NOTGROSCHEN_INFLATION_PCT,
        "notgroschen_target": 0.0,
        "bav_strategy": BAVStrategy.LUMP_SUM.value,
        "bav_retirement_age": 67,
        "bav_payout_end_age": DEFAULT_BAV_PAYOUT_END_AGE,
        "inheritance_gross_amount": 0.0,
        "inheritance_age": 67,
        "inheritance_relationship": InheritanceRelationship.KIND.value,
        "vbl_input_mode": "points",
        "vbl_points": 0.0,
        "vbl_monthly_pension": 0.0,
        "vbl_still_working": False,
        "vbl_start_age": 67,
        "investment_kind": InvestmentKind.ONE_TIME.value,
        "investment_amount": 0.0,
        "investment_age": 67,
        "investment_interest_rate_pct": DEFAULT_INVESTMENT_INTEREST_PCT,
        "investment_monthly_payment": DEFAULT_INVESTMENT_MONTHLY_PAYMENT,
        **_DEPOT_ROW_DEFAULTS,
        **_JOB_ROW_DEFAULTS,
        SCENARIO_FIELD: {},
    }


def state_path() -> Path:
    """Return the cache path for persisted UI state."""
    env_path = os.getenv("WEALTH_APP_STATE_PATH")
    if env_path:
        return Path(env_path).expanduser()
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / ".cache" / "finev" / "wealth_state.json"


def load_cached_state() -> dict[str, Any] | None:
    """Load cached UI state from disk if present."""
    # Only a missing file means "no state": Path.exists() would also hide a
    # read error, and the next autosave would replace the file.
    try:
        with state_path().open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    if not isinstance(data, dict):
        raise ValueError("Cached state must be a JSON object")
    return data


def save_cached_state(state: dict[str, Any]) -> None:
    """Persist UI state to disk."""
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2, sort_keys=True)


def set_aside_cached_state() -> Path:
    """Rename a damaged UI state file so that autosave cannot overwrite it.

    Returns:
        The new path. It is numbered if needed, so that a file set aside
        before is never replaced.
    """
    path = state_path()
    target = path.with_suffix(f".damaged{path.suffix}")
    number = 2
    while target.exists(follow_symlinks=False):
        target = path.with_suffix(f".damaged-{number}{path.suffix}")
        number += 1
    return path.replace(target)


def clear_cached_state() -> None:
    """Remove the cached UI state file if it exists."""
    path = state_path()
    if path.exists():
        path.unlink()


def load_language(cached_state: dict[str, Any] | None) -> str:
    """Load the persisted UI language from cached state.

    The language is a UI-wide preference stored at the top level of the cached
    state (alongside ``assets``/``profile``/``withdrawal``), so a reload restores
    the user's last choice.

    Args:
        cached_state: The loaded cache dict, or ``None`` when no cache exists.

    Returns:
        A supported language code, defaulting to English when absent or
        unrecognised (see :func:`finev.i18n.normalize_language`).
    """
    if not cached_state:
        return normalize_language(None)
    return normalize_language(cached_state.get("language"))


def load_color_scheme(
    cached_state: dict[str, Any] | None, default: ColorScheme
) -> ColorScheme:
    """Load the persisted color scheme from cached state.

    The color scheme is a UI-wide preference stored at the top level of the
    cached state (alongside ``language``), so a navbar toggle survives a reload.
    When absent or unrecognised it falls back to *default* (the value configured
    in ``ui_config.json``).

    Args:
        cached_state: The loaded cache dict, or ``None`` when no cache exists.
        default: The scheme to use when the cache carries no valid choice.

    Returns:
        The persisted scheme, or *default*.
    """
    if not cached_state:
        return default
    raw = cached_state.get("color_scheme")
    if raw is None:
        return default
    try:
        return ColorScheme(str(raw).strip().lower())
    except ValueError:
        return default


def load_log_scale(cached_state: dict[str, Any] | None) -> bool:
    """Load the persisted y-axis log-scale preference from cached state.

    Like ``language`` and ``color_scheme``, the chart's log-scale toggle is a
    UI-wide preference stored at the top level of the cached state so it
    survives a reload. Absent or non-boolean values fall back to ``False``
    (linear scale).

    Args:
        cached_state: The loaded cache dict, or ``None`` when no cache exists.

    Returns:
        ``True`` when the capital axis should use a logarithmic scale.
    """
    if not cached_state:
        return False
    return bool(cached_state.get("log_scale", False))


def load_chart_todays_money(cached_state: dict[str, Any] | None) -> bool:
    """Load whether the forecast chart is shown in today's money.

    Stored like the log-scale preference (:func:`load_log_scale`). A state
    saved before the switch existed has no such key and gets ``False``.

    Args:
        cached_state: The loaded cache dict, or ``None`` when no cache exists.

    Returns:
        ``True`` when the chart amounts should be divided by the price level.
    """
    if not cached_state:
        return False
    return bool(cached_state.get("chart_todays_money", False))


def load_todays_money(cached_state: dict[str, Any] | None) -> bool:
    """Load whether the living costs are shown in today's money.

    Stored like the log-scale preference (:func:`load_log_scale`). A state
    saved before the switch existed has no such key and gets ``False``.

    Args:
        cached_state: The loaded cache dict, or ``None`` when no cache exists.

    Returns:
        ``True`` when the amounts should be divided by the price level.
    """
    if not cached_state:
        return False
    return bool(cached_state.get("todays_money", False))


def default_profile_state() -> dict[str, Any]:
    """Return default profile values for UI inputs."""
    return {
        "current_age_years": 30,
        "current_age_months": 0,
        "retirement_age": 67,
        "end_age": 100,
        "currency": "EUR",
        "average_inflation_rate_pct": 2.0,
        "debt_interest_rate_pct": 8.0,
        "annual_income": 40000.0,
        "annual_salary_growth_pct": 0.5,
        "filing_status": FilingStatus.SINGLE.value,
        "partner_income": 0.0,
        "has_children": True,
        SCENARIO_FIELD: {},
    }


def default_withdrawal_state() -> dict[str, Any]:
    """Return default withdrawal values for UI inputs."""
    return {
        "monthly_withdrawal": 3000.0,
        "state_pension_current_monthly_amount": 350.0,
        "state_pension_growth_per_working_year": 0.0,
        "state_pension_start_age": 67,
        "state_pension_adjustment_rate_pct": 1.0,
        SCENARIO_FIELD: {},
    }


def coerce_float(value: Any, field_name: str) -> float:
    """Convert a cached value to a finite float or raise a clear error."""
    try:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("not a finite number")
    except TypeError, ValueError, OverflowError:
        # "from None" keeps the user's value out of the logged traceback.
        raise ValueError(
            f"Cached state field '{field_name}' must be a number"
        ) from None
    return number


def coerce_scenario(value: Any, field_name: str) -> dict[str, Any]:
    """Convert stored scenario values, keeping only inputs with a slider.

    Args:
        value: The stored object; empty means no scenario values.
        field_name: Name of the field for the error message.

    Returns:
        The scenario values by field name, ``int`` for ages and counts.

    Raises:
        ValueError: If it is not an object or a value is not a number.
    """
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise ValueError(
            f"Cached state field '{field_name}' must be an object"
        )
    result: dict[str, Any] = {}
    for key, raw in value.items():
        name = str(key)
        if not has_slider(name):
            continue
        label = f"{field_name}.{name}"
        if isinstance(raw, bool):
            raise ValueError(f"Cached state field '{label}' must be a number")
        if is_whole(name):
            result[name] = coerce_int(raw, label)
        else:
            result[name] = coerce_float(raw, label)
    return result


def _old_slider_value(
    raw: dict[str, Any], slider: str, field: str, rate_pct: Any
) -> dict[str, float]:
    """Convert a relative slider of an older state into a scenario value.

    Args:
        raw: The stored object with the slider.
        slider: Key of the slider, from -1 to +1.
        field: Key of the rate in percent.
        rate_pct: The rate in percent the slider scaled.

    Returns:
        ``{field: rate * (1 + slider)}``, or nothing for a slider at 0.

    Raises:
        ValueError: If the slider is not a finite number.
    """
    value = raw.get(slider)
    if value in (None, ""):
        return {}
    factor = min(max(coerce_float(value, slider), -1.0), 1.0)
    if factor == 0:
        return {}
    rate = float(rate_pct or 0)
    return {field: round(rate * (1 + factor), 9)}


def coerce_int(value: Any, field_name: str) -> int:
    """Convert a cached value to int or raise a descriptive error."""
    try:
        number = int(value)
        float(number)  # fails for an integer that no input can show
    except TypeError, ValueError, OverflowError:
        # "from None" keeps the user's value out of the logged traceback.
        raise ValueError(
            f"Cached state field '{field_name}' must be an integer"
        ) from None
    return number


def _coerce_depot_field(field: str, value: Any) -> Any:
    """Coerce one ``avd_*`` row value and clamp it to the legal limits.

    Args:
        field: The field name, a key of ``_DEPOT_ROW_DEFAULTS``.
        value: The raw incoming value; empty means "use the default".

    Returns:
        The value to store.
    """
    rules = get_config().avd
    if value in (None, ""):
        return _DEPOT_ROW_DEFAULTS[field]
    if field == "avd_contribute_after_retirement":
        return value is True
    if field == "avd_payout_option":
        try:
            return DepotPayoutOption(str(value)).value
        except ValueError:
            return _DEPOT_ROW_DEFAULTS[field]
    if field in ("avd_children", "avd_child_benefit_end_age"):
        return max(coerce_int(value, f"assets.{field}"), 0)
    if field == "avd_payout_start_age":
        return min(
            max(
                coerce_int(value, f"assets.{field}"),
                rules.auszahlungsbeginn_min_alter,
            ),
            rules.auszahlungsbeginn_max_alter,
        )
    if field == "avd_payout_end_age":
        return max(
            coerce_int(value, f"assets.{field}"),
            rules.auszahlungsplan_ende_min_alter,
        )
    upper = rules.teilkapitalauszahlung_max_anteil * 100
    return min(max(coerce_float(value, f"assets.{field}"), 0.0), upper)


def _coerce_bav_strategy(value: Any) -> str:
    """Return the payout option of a bAV row, also for a value saved before.

    Up to version 0.11 a bAV was moved to the other assets within a year
    (``transfer``), or only its gains were paid out (``income``).

    Args:
        value: The raw incoming value.

    Returns:
        The payout option; an unknown value means all at once.
    """
    if str(value) == "income":
        return BAVStrategy.MONTHLY.value
    try:
        return BAVStrategy(str(value)).value
    except ValueError:
        return BAVStrategy.LUMP_SUM.value


def _bav_payout_end_age(row: dict[str, Any], retirement_age: int) -> int:
    """Return the end age of the bAV payout of a saved row.

    A row saved before the end age existed gets the default, or a later age if
    its payout starts later, so that it still gives a forecast.

    Args:
        row: The saved row.
        retirement_age: The bAV retirement age of the row.

    Returns:
        The end age in years.
    """
    value = row.get("bav_payout_end_age")
    if value not in (None, ""):
        return max(coerce_int(value, "assets.bav_payout_end_age"), 0)
    scenario = coerce_scenario(row.get(SCENARIO_FIELD), "assets.scenario")
    latest_start = max(
        retirement_age, scenario.get("bav_retirement_age", retirement_age)
    )
    return max(DEFAULT_BAV_PAYOUT_END_AGE, latest_start + 1)


def _coerce_job_field(field: str, value: Any) -> Any:
    """Coerce one ``job_*`` row value; negative values become zero.

    Args:
        field: The field name, a key of ``_JOB_ROW_DEFAULTS``.
        value: The raw incoming value; empty means "use the default".

    Returns:
        The value to store.
    """
    if value in (None, ""):
        return _JOB_ROW_DEFAULTS[field]
    if field == "job_gross_monthly_income":
        return max(coerce_float(value, f"assets.{field}"), 0.0)
    return max(coerce_int(value, f"assets.{field}"), 0)


def _gross_job_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return a saved row with its part-time income before taxes.

    Up to version 0.11 the income was entered after taxes, under a name of its
    own. It becomes the gross income that leaves this amount if it is the only
    income of a single person. The old name goes, so this happens only once.

    Args:
        row: The saved row.

    Returns:
        The row, or a changed copy of it.
    """

    def gross(net: Any) -> float:
        amount = coerce_float(net, f"assets.{_OLD_NET_JOB_FIELD}")
        config = get_config()
        only_income = JobCircumstances(
            other_taxable_income=-config.est.sonderausgaben_pauschbetrag_euro
        )
        return round(gross_monthly_pay(amount, only_income, config), 2)

    def converted(values: dict[str, Any]) -> dict[str, Any]:
        rest = {k: v for k, v in values.items() if k != _OLD_NET_JOB_FIELD}
        net = values.get(_OLD_NET_JOB_FIELD)
        if "job_gross_monthly_income" in rest or net in (None, ""):
            return rest
        return {**rest, "job_gross_monthly_income": gross(net)}

    row = converted(row)
    scenario = row.get(SCENARIO_FIELD)
    if isinstance(scenario, dict):
        row[SCENARIO_FIELD] = converted(scenario)
    return row


def normalize_asset_row(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize a cached asset row into a consistent structure."""
    row = _gross_job_row(row)
    name = str(row.get("name", "")).strip() or "New asset"
    try:
        asset_type = AssetType(str(row.get("type", AssetType.ETF.value)))
    except ValueError:
        asset_type = AssetType.ETF
    current_value_raw = row.get("current_value")
    if current_value_raw in (None, ""):
        current_value = 0.0
    else:
        current_value = coerce_float(current_value_raw, "assets.current_value")
    current_value = max(current_value, 0.0)
    rate_value = row.get("annual_gain_rate_pct")
    if rate_value in (None, ""):
        annual_gain_rate_pct = default_gain_pct(asset_type)
    else:
        annual_gain_rate_pct = coerce_float(
            rate_value, "assets.annual_gain_rate_pct"
        )
    monthly_contribution_raw = row.get("monthly_contribution")
    if monthly_contribution_raw in (None, ""):
        monthly_contribution = 0.0
    else:
        monthly_contribution = coerce_float(
            monthly_contribution_raw, "assets.monthly_contribution"
        )
    contribution_growth_raw = row.get("monthly_contribution_growth_pct")
    if contribution_growth_raw in (None, ""):
        monthly_contribution_growth_pct = 0.0
    else:
        monthly_contribution_growth_pct = max(
            coerce_float(
                contribution_growth_raw,
                "assets.monthly_contribution_growth_pct",
            ),
            MIN_ANNUAL_RATE_PCT,
        )
    unrealized_gains_raw = row.get("unrealized_gains")
    if unrealized_gains_raw in (None, ""):
        unrealized_gains = 0.0
    else:
        unrealized_gains = coerce_float(
            unrealized_gains_raw, "assets.unrealized_gains"
        )
    unrealized_gains = max(min(unrealized_gains, current_value), 0.0)
    bav_strategy = _coerce_bav_strategy(row.get("bav_strategy"))
    retirement_age_raw = row.get("bav_retirement_age")
    if retirement_age_raw in (None, ""):
        bav_retirement_age = 67
    else:
        bav_retirement_age = max(
            coerce_int(retirement_age_raw, "assets.bav_retirement_age"), 0
        )
    bav_payout_end_age = _bav_payout_end_age(row, bav_retirement_age)
    notgroschen_raw = row.get("notgroschen")
    if isinstance(notgroschen_raw, bool):
        notgroschen = notgroschen_raw
    elif isinstance(notgroschen_raw, (int, float)):
        notgroschen = bool(notgroschen_raw)
    elif isinstance(notgroschen_raw, str):
        notgroschen = notgroschen_raw.strip().lower() in (
            "1",
            "true",
            "yes",
            "y",
        )
    else:
        notgroschen = False
    keep_inflation_raw = row.get("notgroschen_keep_inflation")
    if isinstance(keep_inflation_raw, bool):
        notgroschen_keep_inflation = keep_inflation_raw
    elif isinstance(keep_inflation_raw, (int, float)):
        notgroschen_keep_inflation = bool(keep_inflation_raw)
    elif isinstance(keep_inflation_raw, str):
        notgroschen_keep_inflation = keep_inflation_raw.strip().lower() in (
            "1",
            "true",
            "yes",
            "y",
        )
    else:
        notgroschen_keep_inflation = False
    notgroschen_rate_raw = row.get("notgroschen_inflation_rate_pct")
    if notgroschen_rate_raw in (None, ""):
        notgroschen_inflation_rate_pct = DEFAULT_NOTGROSCHEN_INFLATION_PCT
    else:
        notgroschen_inflation_rate_pct = max(
            coerce_float(
                notgroschen_rate_raw, "assets.notgroschen_inflation_rate_pct"
            ),
            0.0,
        )
    # States saved before the buffer amount existed protected the whole
    # account, so its balance becomes the amount. A saved 0 or an emptied
    # input keeps nothing.
    protected = asset_type == AssetType.CASH and notgroschen
    notgroschen_target_raw = row.get(
        "notgroschen_target", current_value if protected else 0.0
    )
    if notgroschen_target_raw in (None, ""):
        notgroschen_target = 0.0
    else:
        notgroschen_target = max(
            coerce_float(notgroschen_target_raw, "assets.notgroschen_target"),
            0.0,
        )
    # active flag: accept booleans, numbers, or common strings
    active_raw = row.get("active")
    if isinstance(active_raw, bool):
        active = active_raw
    elif isinstance(active_raw, (int, float)):
        active = bool(active_raw)
    elif isinstance(active_raw, str):
        active = active_raw.strip().lower() in ("1", "true", "yes", "y")
    else:
        active = True
    inheritance_gross_raw = row.get("inheritance_gross_amount")
    if inheritance_gross_raw in (None, ""):
        inheritance_gross_amount = 0.0
    else:
        inheritance_gross_amount = max(
            coerce_float(
                inheritance_gross_raw, "assets.inheritance_gross_amount"
            ),
            0.0,
        )
    inheritance_age_raw = row.get("inheritance_age")
    if inheritance_age_raw in (None, ""):
        inheritance_age = 67
    else:
        inheritance_age = max(
            coerce_int(inheritance_age_raw, "assets.inheritance_age"), 0
        )
    relationship_raw = row.get(
        "inheritance_relationship", InheritanceRelationship.KIND.value
    )
    try:
        inheritance_relationship = InheritanceRelationship(
            str(relationship_raw)
        ).value
    except ValueError:
        inheritance_relationship = InheritanceRelationship.KIND.value
    vbl_input_mode = str(row.get("vbl_input_mode", "points")).strip().lower()
    if vbl_input_mode not in ("points", "euro"):
        vbl_input_mode = "points"
    vbl_points_raw = row.get("vbl_points")
    vbl_points = (
        0.0
        if vbl_points_raw in (None, "")
        else max(coerce_float(vbl_points_raw, "assets.vbl_points"), 0.0)
    )
    vbl_pension_raw = row.get("vbl_monthly_pension")
    vbl_monthly_pension = (
        0.0
        if vbl_pension_raw in (None, "")
        else max(
            coerce_float(vbl_pension_raw, "assets.vbl_monthly_pension"), 0.0
        )
    )
    vbl_still_working_raw = row.get("vbl_still_working")
    if isinstance(vbl_still_working_raw, bool):
        vbl_still_working = vbl_still_working_raw
    elif isinstance(vbl_still_working_raw, (int, float)):
        vbl_still_working = bool(vbl_still_working_raw)
    elif isinstance(vbl_still_working_raw, str):
        vbl_still_working = vbl_still_working_raw.strip().lower() in (
            "1",
            "true",
            "yes",
            "y",
        )
    else:
        vbl_still_working = False
    vbl_start_age_raw = row.get("vbl_start_age")
    vbl_start_age = (
        67
        if vbl_start_age_raw in (None, "")
        else max(coerce_int(vbl_start_age_raw, "assets.vbl_start_age"), 0)
    )
    investment_kind_raw = row.get(
        "investment_kind", InvestmentKind.ONE_TIME.value
    )
    try:
        investment_kind = InvestmentKind(str(investment_kind_raw)).value
    except ValueError:
        investment_kind = InvestmentKind.ONE_TIME.value
    investment_amount_raw = row.get("investment_amount")
    investment_amount = (
        0.0
        if investment_amount_raw in (None, "")
        else max(
            coerce_float(investment_amount_raw, "assets.investment_amount"),
            0.0,
        )
    )
    investment_age_raw = row.get("investment_age")
    investment_age = (
        67
        if investment_age_raw in (None, "")
        else max(coerce_int(investment_age_raw, "assets.investment_age"), 0)
    )
    investment_interest_raw = row.get("investment_interest_rate_pct")
    investment_interest_rate_pct = (
        DEFAULT_INVESTMENT_INTEREST_PCT
        if investment_interest_raw in (None, "")
        else max(
            coerce_float(
                investment_interest_raw, "assets.investment_interest_rate_pct"
            ),
            0.0,
        )
    )
    investment_payment_raw = row.get("investment_monthly_payment")
    investment_monthly_payment = (
        DEFAULT_INVESTMENT_MONTHLY_PAYMENT
        if investment_payment_raw in (None, "")
        else max(
            coerce_float(
                investment_payment_raw, "assets.investment_monthly_payment"
            ),
            0.0,
        )
    )
    return {
        "name": name,
        "type": asset_type.value,
        "current_value": current_value,
        "unrealized_gains": unrealized_gains,
        "annual_gain_rate_pct": annual_gain_rate_pct,
        "monthly_contribution": monthly_contribution,
        "monthly_contribution_growth_pct": monthly_contribution_growth_pct,
        "active": active,
        "notgroschen": notgroschen,
        "notgroschen_keep_inflation": notgroschen_keep_inflation,
        "notgroschen_inflation_rate_pct": notgroschen_inflation_rate_pct,
        "notgroschen_target": notgroschen_target,
        "bav_strategy": bav_strategy,
        "bav_retirement_age": bav_retirement_age,
        "bav_payout_end_age": bav_payout_end_age,
        "inheritance_gross_amount": inheritance_gross_amount,
        "inheritance_age": inheritance_age,
        "inheritance_relationship": inheritance_relationship,
        "vbl_input_mode": vbl_input_mode,
        "vbl_points": vbl_points,
        "vbl_monthly_pension": vbl_monthly_pension,
        "vbl_still_working": vbl_still_working,
        "vbl_start_age": vbl_start_age,
        "investment_kind": investment_kind,
        "investment_amount": investment_amount,
        "investment_age": investment_age,
        "investment_interest_rate_pct": investment_interest_rate_pct,
        "investment_monthly_payment": investment_monthly_payment,
        **{
            field: _coerce_depot_field(field, row.get(field))
            for field in _DEPOT_ROW_DEFAULTS
        },
        **{
            field: _coerce_job_field(field, row.get(field))
            for field in _JOB_ROW_DEFAULTS
        },
        SCENARIO_FIELD: _old_slider_value(
            row, _OLD_GAIN_SLIDER, "annual_gain_rate_pct", annual_gain_rate_pct
        )
        | coerce_scenario(row.get(SCENARIO_FIELD), "assets.scenario"),
    }


def load_asset_rows(
    cached_state: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Load asset rows from cached state or fall back to defaults."""
    if not cached_state:
        return default_asset_rows()
    raw_assets = cached_state.get("assets")
    if raw_assets is None:
        return default_asset_rows()
    if not isinstance(raw_assets, list):
        raise ValueError("Cached assets must be a list")
    rows: list[dict[str, Any]] = []
    for row in raw_assets:
        if not isinstance(row, dict):
            raise ValueError("Cached asset rows must be objects")
        rows.append(normalize_asset_row(row))
    return rows


def load_profile_state(cached_state: dict[str, Any] | None) -> dict[str, Any]:
    """Load profile state from cached data or fall back to defaults."""
    profile_state = default_profile_state()
    if not cached_state:
        return profile_state
    raw_profile = cached_state.get("profile")
    if raw_profile is None:
        return profile_state
    if not isinstance(raw_profile, dict):
        raise ValueError("Cached profile must be an object")
    if raw_profile.get("current_age_years") not in (None, ""):
        profile_state["current_age_years"] = coerce_int(
            raw_profile.get("current_age_years"), "profile.current_age_years"
        )
    if raw_profile.get("current_age_months") not in (None, ""):
        profile_state["current_age_months"] = coerce_int(
            raw_profile.get("current_age_months"), "profile.current_age_months"
        )
    if raw_profile.get("retirement_age") not in (None, ""):
        profile_state["retirement_age"] = coerce_int(
            raw_profile.get("retirement_age"), "profile.retirement_age"
        )
    if raw_profile.get("end_age") not in (None, ""):
        profile_state["end_age"] = coerce_int(
            raw_profile.get("end_age"), "profile.end_age"
        )
    if "currency" in raw_profile:
        profile_state["currency"] = str(raw_profile.get("currency") or "EUR")
    if raw_profile.get("average_inflation_rate_pct") not in (None, ""):
        profile_state["average_inflation_rate_pct"] = coerce_float(
            raw_profile.get("average_inflation_rate_pct"),
            "profile.average_inflation_rate_pct",
        )
    if raw_profile.get("debt_interest_rate_pct") not in (None, ""):
        profile_state["debt_interest_rate_pct"] = coerce_float(
            raw_profile.get("debt_interest_rate_pct"),
            "profile.debt_interest_rate_pct",
        )
    if raw_profile.get("annual_income") not in (None, ""):
        profile_state["annual_income"] = coerce_float(
            raw_profile.get("annual_income"), "profile.annual_income"
        )
    if raw_profile.get("annual_salary_growth_pct") not in (None, ""):
        profile_state["annual_salary_growth_pct"] = coerce_float(
            raw_profile.get("annual_salary_growth_pct"),
            "profile.annual_salary_growth_pct",
        )
    if raw_profile.get("filing_status") == FilingStatus.MARRIED.value:
        profile_state["filing_status"] = FilingStatus.MARRIED.value
    if raw_profile.get("partner_income") not in (None, ""):
        profile_state["partner_income"] = max(
            coerce_float(
                raw_profile.get("partner_income"), "profile.partner_income"
            ),
            0.0,
        )
    profile_state["has_children"] = (
        raw_profile.get("has_children") is not False
    )
    profile_state[SCENARIO_FIELD] = _old_slider_value(
        raw_profile,
        "average_inflation_rate_slider",
        "average_inflation_rate_pct",
        profile_state["average_inflation_rate_pct"],
    ) | coerce_scenario(raw_profile.get(SCENARIO_FIELD), "profile.scenario")
    return profile_state


def load_withdrawal_state(
    cached_state: dict[str, Any] | None,
) -> dict[str, Any]:
    """Load withdrawal state from cached data or fall back to defaults."""
    withdrawal_state = default_withdrawal_state()
    if not cached_state:
        return withdrawal_state
    raw_withdrawal = cached_state.get("withdrawal")
    if raw_withdrawal is None:
        return withdrawal_state
    if not isinstance(raw_withdrawal, dict):
        raise ValueError("Cached withdrawal must be an object")
    if raw_withdrawal.get("monthly_withdrawal") not in (None, ""):
        withdrawal_state["monthly_withdrawal"] = coerce_float(
            raw_withdrawal.get("monthly_withdrawal"),
            "withdrawal.monthly_withdrawal",
        )
    if raw_withdrawal.get("state_pension_current_monthly_amount") not in (
        None,
        "",
    ):
        withdrawal_state["state_pension_current_monthly_amount"] = (
            coerce_float(
                raw_withdrawal.get("state_pension_current_monthly_amount"),
                "withdrawal.state_pension_current_monthly_amount",
            )
        )
    if raw_withdrawal.get("state_pension_growth_per_working_year") not in (
        None,
        "",
    ):
        withdrawal_state["state_pension_growth_per_working_year"] = (
            coerce_float(
                raw_withdrawal.get("state_pension_growth_per_working_year"),
                "withdrawal.state_pension_growth_per_working_year",
            )
        )
    if raw_withdrawal.get("state_pension_start_age") not in (None, ""):
        withdrawal_state["state_pension_start_age"] = coerce_int(
            raw_withdrawal.get("state_pension_start_age"),
            "withdrawal.state_pension_start_age",
        )
    if raw_withdrawal.get("state_pension_adjustment_rate_pct") not in (
        None,
        "",
    ):
        withdrawal_state["state_pension_adjustment_rate_pct"] = coerce_float(
            raw_withdrawal.get("state_pension_adjustment_rate_pct"),
            "withdrawal.state_pension_adjustment_rate_pct",
        )
    withdrawal_state[SCENARIO_FIELD] = _old_slider_value(
        raw_withdrawal,
        "state_pension_adjustment_rate_slider",
        "state_pension_adjustment_rate_pct",
        withdrawal_state["state_pension_adjustment_rate_pct"],
    ) | coerce_scenario(
        raw_withdrawal.get(SCENARIO_FIELD), "withdrawal.scenario"
    )
    return withdrawal_state


def _depot_fields_from_row(row: dict[str, Any]) -> dict[str, Any]:
    """Return the ``avd_*`` arguments of an Asset for a UI row."""
    values = {
        field: _coerce_depot_field(field, row.get(field))
        for field in _DEPOT_ROW_DEFAULTS
    }

    return {
        "avd_children": values["avd_children"],
        "avd_child_benefit_end_age": (
            None
            if values["avd_child_benefit_end_age"] == ""
            else values["avd_child_benefit_end_age"]
        ),
        "avd_contribute_after_retirement": values[
            "avd_contribute_after_retirement"
        ],
        "avd_payout_option": DepotPayoutOption(values["avd_payout_option"]),
        "avd_lump_sum_ratio": float(values["avd_lump_sum_ratio_pct"]) / 100,
        "avd_payout_start_age": values["avd_payout_start_age"],
        "avd_payout_end_age": values["avd_payout_end_age"],
    }


def _scenario_diff[T: (Asset, UserProfile, StatePension)](
    entered: T, moved: T
) -> T:
    """Return the entered item with the changed fields as scenario values."""
    changed = {
        item.name: getattr(moved, item.name)
        for item in fields(entered)
        if item.name != SCENARIO_FIELD
        and getattr(moved, item.name) != getattr(entered, item.name)
    }
    return replace(entered, scenario=changed) if changed else entered


def asset_from_row(row: dict[str, Any]) -> Asset:
    """Build an Asset instance from a UI row definition.

    The scenario values of an active row become those of the asset, in the
    fields of the asset they change (a VBL point count changes the pension,
    unrealized gains change the cost basis).

    Args:
        row: The asset row.

    Returns:
        The asset.
    """
    asset = _asset_from_values(row)
    scenario = row.get(SCENARIO_FIELD) or {}
    if not scenario or not asset.active:
        return asset
    moved = _asset_from_values({**row, **scenario})
    return _scenario_diff(asset, moved)


def _asset_from_values(row: dict[str, Any]) -> Asset:
    """Build an Asset instance from the entered values of a UI row."""
    asset_type = AssetType(str(row.get("type")))
    active = bool(row.get("active", True))
    name = str(row.get("name", "")).strip()

    if asset_type == AssetType.INHERITANCE:
        gross_amount = float(row.get("inheritance_gross_amount") or 0)
        inheritance_age = int(row.get("inheritance_age") or 67)
        try:
            relationship = InheritanceRelationship(
                str(
                    row.get(
                        "inheritance_relationship",
                        InheritanceRelationship.KIND.value,
                    )
                )
            )
        except ValueError:
            relationship = InheritanceRelationship.KIND
        return Asset(
            name=name,
            asset_type=asset_type,
            current_value=0.0,
            active=active,
            inheritance_gross_amount=gross_amount if active else 0.0,
            inheritance_age=inheritance_age,
            inheritance_relationship=relationship,
        )

    if asset_type == AssetType.INVESTMENT:
        try:
            kind = InvestmentKind(
                str(row.get("investment_kind", InvestmentKind.ONE_TIME.value))
            )
        except ValueError:
            kind = InvestmentKind.ONE_TIME
        return Asset(
            name=name,
            asset_type=asset_type,
            current_value=0.0,
            active=active,
            investment_kind=kind,
            # An inactive purchase is zeroed rather than validated away, so a
            # hidden what-if row can never block the forecast.
            investment_amount=float(row.get("investment_amount") or 0)
            if active
            else 0.0,
            investment_age=int(row.get("investment_age") or 67),
            investment_interest_rate=float(
                row.get("investment_interest_rate_pct") or 0
            )
            / 100,
            investment_monthly_payment=float(
                row.get("investment_monthly_payment") or 0
            ),
        )

    if asset_type == AssetType.VBL_KLASSIK:
        point_value = get_config().vbl.rente_pro_punkt_euro
        input_mode = str(row.get("vbl_input_mode", "points")).strip().lower()
        if input_mode == "euro":
            monthly_pension = float(row.get("vbl_monthly_pension") or 0)
        else:
            monthly_pension = float(row.get("vbl_points") or 0) * point_value
        still_working = bool(row.get("vbl_still_working", False))
        # The "still in public service" option earns one Versorgungspunkt per
        # working year, i.e. one point's euro value of extra monthly pension.
        growth = point_value if still_working else 0.0
        vbl_start_age = int(row.get("vbl_start_age") or 67)
        return Asset(
            name=name,
            asset_type=asset_type,
            current_value=0.0,
            active=active,
            vbl_monthly_pension=monthly_pension if active else 0.0,
            vbl_monthly_growth_per_working_year=growth if active else 0.0,
            vbl_start_age=vbl_start_age,
        )

    if asset_type == AssetType.PART_TIME_INCOME:
        return Asset(
            name=name,
            asset_type=asset_type,
            current_value=0.0,
            active=active,
            **{
                field: _coerce_job_field(field, row.get(field))
                for field in _JOB_ROW_DEFAULTS
            },
        )

    rate_pct = row.get("annual_gain_rate_pct")
    annual_rate: float | None
    if rate_pct is None or rate_pct == "":
        annual_rate = None
    else:
        annual_rate = float(rate_pct) / 100
    current_value = float(row.get("current_value") or 0)
    unrealized_gains = float(row.get("unrealized_gains") or 0)
    unrealized_gains = min(unrealized_gains, current_value)
    initial_cost_basis = current_value - unrealized_gains
    bav_retirement_age = int(row.get("bav_retirement_age") or 67)
    is_cash = asset_type == AssetType.CASH
    is_depot = asset_type == AssetType.ALTERSVORSORGEDEPOT
    if is_depot or asset_type == AssetType.BAV:
        # Gains inside them are not taxed separately, so the row has no such
        # input; drop a value left over from another type or an old state.
        initial_cost_basis = current_value
    contribution_growth_pct = max(
        float(row.get("monthly_contribution_growth_pct") or 0),
        MIN_ANNUAL_RATE_PCT,
    )
    return Asset(
        name=name,
        asset_type=asset_type,
        current_value=current_value if active else 0.0,
        initial_cost_basis=initial_cost_basis if active else 0.0,
        annual_gain_rate=annual_rate,
        monthly_contribution=float(row.get("monthly_contribution") or 0)
        if active
        else 0.0,
        monthly_contribution_growth_rate=contribution_growth_pct / 100,
        active=active,
        # Only a Cash row can be a buffer; a stale flag left on a row whose
        # type was switched is dropped rather than rejected by the engine.
        notgroschen=is_cash and bool(row.get("notgroschen", False)),
        notgroschen_keep_inflation=is_cash
        and bool(row.get("notgroschen_keep_inflation", False)),
        notgroschen_inflation_rate=(
            float(row.get("notgroschen_inflation_rate_pct") or 0) / 100
            if is_cash
            else 0.0
        ),
        notgroschen_target=(
            float(row.get("notgroschen_target") or 0) if is_cash else 0.0
        ),
        bav_strategy=BAVStrategy(
            _coerce_bav_strategy(row.get("bav_strategy"))
        ),
        bav_retirement_age=bav_retirement_age,
        bav_payout_end_age=int(
            row.get("bav_payout_end_age") or DEFAULT_BAV_PAYOUT_END_AGE
        ),
        **(_depot_fields_from_row(row) if is_depot else {}),
    )


def apply_type_change_defaults(
    row: dict[str, Any], new_type: AssetType
) -> None:
    """Fill in type-appropriate default fields when an asset's type changes.

    Call this *before* writing the new type onto ``row`` (it reads the previous
    type to decide whether the gain rate was left at its default and should
    therefore track the new type's default). The row loses its scenario
    values, because they were set for the old type.

    Args:
        row: The asset row being edited (mutated in place).
        new_type: The asset type the row is changing to.
    """
    previous_type = AssetType(str(row.get("type")))
    if new_type != previous_type:
        row[SCENARIO_FIELD] = {}
    if new_type != AssetType.INHERITANCE:
        current_default = (
            default_gain_pct(previous_type)
            if previous_type != AssetType.INHERITANCE
            else default_gain_pct(new_type)
        )
        if row.get("annual_gain_rate_pct") in (None, "", current_default):
            row["annual_gain_rate_pct"] = default_gain_pct(new_type)
        if row.get("unrealized_gains") in (None, ""):
            row["unrealized_gains"] = 0.0
        if row.get("monthly_contribution_growth_pct") in (None, ""):
            row["monthly_contribution_growth_pct"] = 0.0
        if row.get("notgroschen") is None:
            row["notgroschen"] = False
        if row.get("notgroschen_keep_inflation") is None:
            row["notgroschen_keep_inflation"] = False
        if row.get("notgroschen_inflation_rate_pct") in (None, ""):
            row["notgroschen_inflation_rate_pct"] = (
                DEFAULT_NOTGROSCHEN_INFLATION_PCT
            )
        if row.get("notgroschen_target") in (None, ""):
            row["notgroschen_target"] = 0.0
        if row.get("bav_strategy") in (None, ""):
            row["bav_strategy"] = BAVStrategy.LUMP_SUM.value
        if row.get("bav_retirement_age") in (None, ""):
            row["bav_retirement_age"] = 67
        if row.get("bav_payout_end_age") in (None, ""):
            row["bav_payout_end_age"] = DEFAULT_BAV_PAYOUT_END_AGE
    if row.get("inheritance_gross_amount") in (None, ""):
        row["inheritance_gross_amount"] = 0.0
    if row.get("inheritance_age") in (None, ""):
        row["inheritance_age"] = 67
    if row.get("inheritance_relationship") in (None, ""):
        row["inheritance_relationship"] = InheritanceRelationship.KIND.value
    if row.get("vbl_input_mode") in (None, ""):
        row["vbl_input_mode"] = "points"
    if row.get("vbl_points") in (None, ""):
        row["vbl_points"] = 0.0
    if row.get("vbl_monthly_pension") in (None, ""):
        row["vbl_monthly_pension"] = 0.0
    if row.get("vbl_still_working") is None:
        row["vbl_still_working"] = False
    if row.get("vbl_start_age") in (None, ""):
        row["vbl_start_age"] = 67
    if row.get("investment_kind") in (None, ""):
        row["investment_kind"] = InvestmentKind.ONE_TIME.value
    if row.get("investment_amount") in (None, ""):
        row["investment_amount"] = 0.0
    if row.get("investment_age") in (None, ""):
        row["investment_age"] = 67
    if row.get("investment_interest_rate_pct") in (None, ""):
        row["investment_interest_rate_pct"] = DEFAULT_INVESTMENT_INTEREST_PCT
    if row.get("investment_monthly_payment") in (None, ""):
        row["investment_monthly_payment"] = DEFAULT_INVESTMENT_MONTHLY_PAYMENT
    for field, default in (_DEPOT_ROW_DEFAULTS | _JOB_ROW_DEFAULTS).items():
        row.setdefault(field, default)


def coerce_asset_field(row: dict[str, Any], field: str, value: Any) -> Any:
    """Coerce and clamp a single edited asset-row field value.

    Args:
        row: The asset row being edited (read-only here; used to clamp
            ``unrealized_gains`` against the row's current value).
        field: The field being edited.
        value: The raw incoming value.

    Returns:
        The coerced/clamped value to store for ``field`` (unchanged for fields
        with no special handling).
    """
    if field in _DEPOT_ROW_DEFAULTS:
        return _coerce_depot_field(field, value)
    if field in _JOB_ROW_DEFAULTS:
        return _coerce_job_field(field, value)
    if field == SCENARIO_FIELD:
        return coerce_scenario(value, f"assets.{field}")
    if field == "bav_strategy":
        return _coerce_bav_strategy(value)
    if field == "inheritance_relationship":
        try:
            return InheritanceRelationship(str(value)).value
        except ValueError:
            return InheritanceRelationship.KIND.value
    if field == "inheritance_gross_amount":
        return max(float(value or 0), 0.0)
    if field == "inheritance_age":
        return max(int(value or 0), 0)
    if field in ("notgroschen", "notgroschen_keep_inflation"):
        return bool(value)
    if field in ("notgroschen_inflation_rate_pct", "notgroschen_target"):
        return max(float(value or 0), 0.0)
    if field == "monthly_contribution_growth_pct":
        return max(float(value or 0), MIN_ANNUAL_RATE_PCT)
    if field == "unrealized_gains":
        current_value = float(row.get("current_value") or 0)
        return max(min(float(value or 0), current_value), 0.0)
    if field == "bav_retirement_age":
        return max(int(value or 0), 0)
    if field == "bav_payout_end_age":
        return max(int(value or DEFAULT_BAV_PAYOUT_END_AGE), 0)
    if field == "vbl_input_mode":
        return str(value) if str(value) in ("points", "euro") else "points"
    if field in ("vbl_points", "vbl_monthly_pension"):
        return max(float(value or 0), 0.0)
    if field == "vbl_still_working":
        return bool(value)
    if field == "vbl_start_age":
        return max(int(value or 0), 0)
    if field == "investment_kind":
        try:
            return InvestmentKind(str(value)).value
        except ValueError:
            return InvestmentKind.ONE_TIME.value
    if field in (
        "investment_amount",
        "investment_interest_rate_pct",
        "investment_monthly_payment",
    ):
        return max(float(value or 0), 0.0)
    if field == "investment_age":
        return max(int(value or 0), 0)
    return value


def _profile_from_values(
    values: dict[str, Any], start_year: int
) -> UserProfile:
    """Build the profile from the entered values of the profile tile."""
    status = FilingStatus(
        str(values.get("filing_status") or FilingStatus.SINGLE.value)
    )
    return UserProfile(
        current_age_years=int(values.get("current_age_years") or 0),
        current_age_months=int(values.get("current_age_months") or 0),
        retirement_age=int(values.get("retirement_age") or 0),
        end_age=int(values.get("end_age") or 0),
        currency=str(values.get("currency") or "EUR"),
        average_inflation_rate=float(
            values.get("average_inflation_rate_pct") or 0.0
        )
        / 100,
        debt_interest_rate=float(values.get("debt_interest_rate_pct") or 0.0)
        / 100,
        filing_status=status,
        # The input is hidden for a single person, so its value is left out.
        partner_income=(
            float(values.get("partner_income") or 0)
            if status is FilingStatus.MARRIED
            else 0.0
        ),
        childless=values.get("has_children") is False,
        start_year=start_year,
    )


def _pension_from_values(values: dict[str, Any]) -> StatePension:
    """Build the state pension from the entered values of its inputs."""
    monthly_growth = estimate_monthly_growth_per_working_year(
        float(values.get("annual_income") or 0), get_config().drv
    )
    return StatePension(
        current_monthly_amount=float(
            values.get("state_pension_current_monthly_amount") or 0
        ),
        monthly_growth_per_working_year=float(monthly_growth),
        salary_growth_rate=float(values.get("annual_salary_growth_pct") or 0)
        / 100,
        annual_income=float(values.get("annual_income") or 0),
        start_age=int(values.get("state_pension_start_age") or 67),
        adjustment_rate=float(
            values.get("state_pension_adjustment_rate_pct") or 0.0
        )
        / 100,
    )


def forecast_inputs(
    rows: list[dict[str, Any]],
    profile: dict[str, Any],
    withdrawal: dict[str, Any],
    *,
    start_year: int = DEFAULT_START_YEAR,
) -> tuple[UserProfile, list[Asset], WithdrawalPlan]:
    """Build the forecast inputs, with scenario values, from the UI state.

    The profile tile shows the monthly withdrawal and the state pension tile
    the annual income, so each tile's scenario values are applied to the
    values of both dicts.

    Args:
        rows: The asset rows.
        profile: The profile state, as ``load_profile_state`` returns it.
        withdrawal: The withdrawal state, as ``load_withdrawal_state``
            returns it.
        start_year: Calendar year in which the forecast starts.

    Returns:
        The profile, the assets and the withdrawal plan, with a state
        pension, each with its scenario values.
    """
    values = {**profile, **withdrawal}
    values.pop(SCENARIO_FIELD, None)
    scenario = {
        **(profile.get(SCENARIO_FIELD) or {}),
        **(withdrawal.get(SCENARIO_FIELD) or {}),
    }
    moved = {**values, **scenario}
    user = _scenario_diff(
        _profile_from_values(values, start_year),
        _profile_from_values(moved, start_year),
    )
    pension = _scenario_diff(
        _pension_from_values(values), _pension_from_values(moved)
    )
    entered_withdrawal = float(values.get("monthly_withdrawal") or 0)
    moved_withdrawal = float(moved.get("monthly_withdrawal") or 0)
    plan = WithdrawalPlan(
        monthly_withdrawal=entered_withdrawal,
        state_pension=pension,
        scenario=(
            {"monthly_withdrawal": moved_withdrawal}
            if moved_withdrawal != entered_withdrawal
            else {}
        ),
    )
    return user, [asset_from_row(row) for row in rows], plan
