"""Tests of the slider positions in ``finev.ui_scenario``."""

from __future__ import annotations

from typing import Any

import pytest

from finev.forecast import forecast_wealth
from finev.models import (
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    InvestmentKind,
)
from finev.ui_scenario import (
    PENSION_FIELDS,
    PROFILE_FIELDS,
    asset_fields,
    format_value,
    has_slider,
    is_whole,
    settle_scenario,
    slider_range,
)
from finev.ui_state import (
    apply_type_change_defaults,
    default_profile_state,
    default_withdrawal_state,
    forecast_inputs,
    new_asset_row,
)


def _row(asset_type: AssetType, **values: Any) -> dict[str, Any]:
    """Return a new row of a type with made-up figures."""
    row = new_asset_row()
    apply_type_change_defaults(row, asset_type)
    row["type"] = asset_type.value
    row["name"] = f"Test {asset_type.value}"
    row.update(values)
    return row


#: One row of each kind of tile, with every slider shown and enabled.
_ROWS = {
    "etf": _row(
        AssetType.ETF,
        current_value=20_000.0,
        unrealized_gains=4_000.0,
        monthly_contribution=300.0,
        monthly_contribution_growth_pct=1.0,
    ),
    "cash": _row(
        AssetType.CASH,
        current_value=5_000.0,
        unrealized_gains=100.0,
        monthly_contribution=50.0,
        notgroschen=True,
        notgroschen_target=4_000.0,
        notgroschen_keep_inflation=True,
    ),
    "spare cash": _row(
        AssetType.CASH, name="Spare cash", current_value=1_000.0
    ),
    "bav": _row(
        AssetType.BAV,
        current_value=8_000.0,
        monthly_contribution=100.0,
        bav_strategy=BAVStrategy.MONTHLY.value,
    ),
    "depot": _row(
        AssetType.ALTERSVORSORGEDEPOT,
        current_value=3_000.0,
        monthly_contribution=150.0,
        avd_children=1,
        avd_child_benefit_end_age=25,
        avd_payout_option=DepotPayoutOption.LUMP_SUM.value,
    ),
    "inheritance": _row(AssetType.INHERITANCE, inheritance_gross_amount=1e5),
    "loan": _row(
        AssetType.INVESTMENT,
        investment_kind=InvestmentKind.LONG_TERM.value,
        investment_amount=200_000.0,
        investment_interest_rate_pct=3.5,
        investment_monthly_payment=1_000.0,
        investment_age=40,
    ),
    "vbl": _row(AssetType.VBL_KLASSIK, vbl_points=20.0),
    "job": _row(AssetType.PART_TIME_INCOME, job_gross_monthly_income=1_500.0),
}


def _tile_values() -> dict[str, Any]:
    """Return the values of the profile and the state pension tiles."""
    return {**default_profile_state(), **default_withdrawal_state()} | {
        "end_age": 90,
        "filing_status": "married",
        "partner_income": 30_000.0,
    }


def _run(
    profile_scenario: dict[str, Any],
    pension_scenario: dict[str, Any],
    rows: list[dict[str, Any]],
) -> None:
    profile = default_profile_state() | {
        "end_age": 90,
        "filing_status": "married",
        "partner_income": 30_000.0,
        "scenario": profile_scenario,
    }
    withdrawal = default_withdrawal_state() | {"scenario": pension_scenario}
    forecast_wealth(*forecast_inputs(rows, profile, withdrawal))


def _cases() -> list[tuple[str, str]]:
    cases = [("profile", field) for field in PROFILE_FIELDS]
    cases += [("pension", field) for field in PENSION_FIELDS]
    for key, row in _ROWS.items():
        if key == "spare cash":
            continue
        cases += [(key, field) for field in asset_fields(row)]
    return cases


@pytest.mark.parametrize(("tile", "field"), _cases())
@pytest.mark.spec("SCEN-08")
def test_every_extreme_position_gives_a_valid_forecast(
    tile: str, field: str
) -> None:
    values = _ROWS.get(tile, _tile_values())
    span = slider_range(field, values, {})

    assert not span.disabled
    if values[field] != "":
        assert span.positions[span.entered] == float(values[field])
    assert list(span.positions) == sorted(set(span.positions))
    if is_whole(field):
        assert all(value == int(value) for value in span.positions)
    for value in (span.positions[0], span.positions[-1]):
        scenario = {field: value}
        if tile == "profile":
            _run(scenario, {}, list(_ROWS.values()))
        elif tile == "pension":
            _run({}, scenario, list(_ROWS.values()))
        else:
            rows = [
                row | {"scenario": scenario} if key == tile else row
                for key, row in _ROWS.items()
            ]
            _run({}, {}, rows)


@pytest.mark.spec("SCEN-08")
def test_entered_value_is_a_position() -> None:
    values = _ROWS["etf"] | {"annual_gain_rate_pct": 6.03}
    span = slider_range("annual_gain_rate_pct", values, {})
    assert span.positions[span.entered] == 6.03
    assert span.positions[0] == pytest.approx(1.03)
    assert span.positions[-1] == pytest.approx(11.03)


@pytest.mark.parametrize(
    ("field", "low", "high"),
    [("avd_payout_start_age", 65, 70)],
)
@pytest.mark.spec("SCEN-08")
def test_legal_ages_have_only_legal_positions(
    field: str, low: int, high: int
) -> None:
    span = slider_range(field, _ROWS["depot"], {})
    assert span.positions == tuple(float(a) for a in range(low, high + 1))


@pytest.mark.spec("SCEN-08")
def test_state_pension_start_age_has_only_legal_positions() -> None:
    span = slider_range("state_pension_start_age", _tile_values(), {})
    assert span.positions == tuple(float(a) for a in range(63, 68))


@pytest.mark.spec("SCEN-08")
def test_amount_positions_step_from_the_entered_value() -> None:
    span = slider_range("monthly_contribution", _ROWS["etf"], {})
    assert span.positions[0] == 0.0
    assert span.positions[-1] == 600.0
    assert 310.0 in span.positions
    assert 300.0 in span.positions


@pytest.mark.spec("SCEN-08")
def test_cross_field_limits_use_the_other_scenario_values() -> None:
    gains = slider_range(
        "unrealized_gains", _ROWS["etf"], {"current_value": 5_000.0}
    )
    assert max(gains.positions) == 5_000.0
    assert 4_000.0 in gains.positions

    end = slider_range("job_end_age", _ROWS["job"], {"job_start_age": 64})
    assert min(end.positions) == 65.0

    contribution = slider_range("monthly_contribution", _ROWS["depot"], {})
    assert max(contribution.positions) == 300.0
    assert max(contribution.positions) * 12 <= 6_840


@pytest.mark.spec("SCEN-08")
def test_a_value_that_breaks_a_limit_moves_to_the_nearest_position() -> None:
    row = _ROWS["etf"]
    fields = asset_fields(row)
    scenario = {"unrealized_gains": 7_000.0}

    settled = settle_scenario(
        fields, row, scenario | {"current_value": 6_000.0}, "current_value"
    )

    assert settled == {"current_value": 6_000.0, "unrealized_gains": 6_000.0}


def test_values_equal_to_entered_or_of_hidden_inputs_are_dropped() -> None:
    row = _ROWS["etf"]
    scenario = {"current_value": 20_000.0, "job_start_age": 50}
    assert settle_scenario(asset_fields(row), row, scenario) == {}


@pytest.mark.spec("SCEN-08")
def test_an_input_without_a_value_disables_its_slider() -> None:
    empty_age = slider_range(
        "avd_child_benefit_end_age",
        _ROWS["depot"] | {"avd_child_benefit_end_age": ""},
        {},
    )
    zero = slider_range(
        "current_value", _ROWS["etf"] | {"current_value": 0}, {}
    )
    assert empty_age.disabled
    assert zero.disabled


@pytest.mark.spec("SCEN-08")
def test_an_empty_input_with_a_default_starts_at_the_default() -> None:
    row = _ROWS["bav"] | {"annual_gain_rate_pct": ""}
    span = slider_range("annual_gain_rate_pct", row, {})
    assert span.positions[span.entered] == 2.0


@pytest.mark.spec("SCEN-08")
def test_a_valid_scenario_value_outside_the_window_widens_it() -> None:
    span = slider_range(
        "retirement_age", _tile_values(), {"retirement_age": 50}
    )
    assert span.positions[0] == 50.0
    assert span.positions[span.value] == 50.0


@pytest.mark.spec("SCEN-01")
def test_inputs_without_a_slider() -> None:
    for field in (
        "current_age_years",
        "current_age_months",
        "end_age",
        "currency",
        "name",
        "type",
    ):
        assert not has_slider(field)


@pytest.mark.parametrize(
    ("field", "value", "text"),
    [
        ("retirement_age", 62.0, "62"),
        ("annual_gain_rate_pct", 9.0, "9.0%"),
        ("annual_gain_rate_pct", 6.03, "6.03%"),
        ("avd_lump_sum_ratio_pct", 25.0, "25%"),
        ("monthly_contribution", 1_500.0, "1,500 EUR"),
        ("monthly_contribution", 12.5, "12.5 EUR"),
        ("vbl_points", 21.5, "21.5"),
    ],
)
@pytest.mark.spec("SCEN-06")
def test_values_are_formatted_with_their_unit(
    field: str, value: float, text: str
) -> None:
    assert format_value(field, value, "EUR") == text


@pytest.mark.spec("SCEN-08")
def test_the_buffer_amount_slider_reaches_zero() -> None:
    positions = slider_range("notgroschen_target", _ROWS["cash"], {}).positions

    assert positions[0] == 0
    assert 4_000.0 in positions


@pytest.mark.spec("SCEN-08", "BAV-09")
def test_the_bav_ages_stay_in_order_in_a_scenario() -> None:
    """With a monthly payout, the start slider stays below the end age."""
    row = _ROWS["bav"] | {"bav_retirement_age": 80, "bav_payout_end_age": 85}
    assert slider_range("bav_retirement_age", row, {}).positions[-1] == 84
    assert slider_range("bav_payout_end_age", row, {}).positions[0] == 81
    later = {"bav_retirement_age": 83}
    assert slider_range("bav_payout_end_age", row, later).positions[0] == 84

    at_once = row | {"bav_strategy": BAVStrategy.LUMP_SUM.value}
    assert slider_range("bav_retirement_age", at_once, {}).positions[-1] == 90
    assert "bav_payout_end_age" in asset_fields(row)
    assert "bav_payout_end_age" not in asset_fields(at_once)
    assert "unrealized_gains" not in asset_fields(row)
