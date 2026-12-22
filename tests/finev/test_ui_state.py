"""Unit tests for asset-row editing logic extracted from the UI closure."""

from __future__ import annotations

import json
from typing import Any

import pytest

from finev.forecast import forecast_wealth
from finev.models import (
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    InheritanceRelationship,
    InvestmentKind,
    UserProfile,
    with_scenario,
)
from finev.ui_config import ColorScheme
from finev.ui_state import (
    MIN_ANNUAL_RATE_PCT,
    apply_type_change_defaults,
    asset_from_row,
    coerce_asset_field,
    coerce_scenario,
    default_asset_rows,
    default_gain_pct,
    default_profile_state,
    default_withdrawal_state,
    forecast_inputs,
    load_asset_rows,
    load_color_scheme,
    load_language,
    load_log_scale,
    load_profile_state,
    load_withdrawal_state,
    new_asset_row,
    normalize_asset_row,
)


@pytest.mark.spec("UI-01", "UI-04")
def test_load_language_defaults_to_english_without_cache() -> None:
    assert load_language(None) == "en"
    assert load_language({}) == "en"


def test_load_color_scheme_falls_back_to_default() -> None:
    assert load_color_scheme(None, ColorScheme.AUTO) is ColorScheme.AUTO
    assert load_color_scheme({}, ColorScheme.LIGHT) is ColorScheme.LIGHT
    # Key present but null value also falls back.
    assert (
        load_color_scheme({"color_scheme": None}, ColorScheme.DARK)
        is ColorScheme.DARK
    )


def test_load_log_scale_defaults_to_false() -> None:
    assert load_log_scale(None) is False
    assert load_log_scale({}) is False
    assert load_log_scale({"log_scale": False}) is False


def test_load_log_scale_reads_persisted_value() -> None:
    assert load_log_scale({"log_scale": True}) is True


def test_load_color_scheme_reads_persisted_value() -> None:
    assert (
        load_color_scheme({"color_scheme": "dark"}, ColorScheme.AUTO)
        is ColorScheme.DARK
    )
    assert (
        load_color_scheme({"color_scheme": " LIGHT "}, ColorScheme.AUTO)
        is ColorScheme.LIGHT
    )


def test_load_color_scheme_ignores_unknown_value() -> None:
    assert (
        load_color_scheme({"color_scheme": "sepia"}, ColorScheme.DARK)
        is ColorScheme.DARK
    )


@pytest.mark.spec("UI-01")
def test_load_language_reads_persisted_value() -> None:
    assert load_language({"language": "de"}) == "de"


def test_load_language_normalizes_unknown_value() -> None:
    assert load_language({"language": "fr"}) == "en"
    assert load_language({"language": ""}) == "en"


def test_new_asset_row_defaults() -> None:
    row = new_asset_row()
    assert row["type"] == AssetType.ETF.value
    assert row["active"] is True
    assert row["annual_gain_rate_pct"] == default_gain_pct(AssetType.ETF)


def test_new_asset_row_includes_vbl_defaults() -> None:
    row = new_asset_row()
    assert row["vbl_input_mode"] == "points"
    assert row["vbl_points"] == 0.0
    assert row["vbl_still_working"] is False
    assert row["vbl_start_age"] == 67


def test_type_change_fills_vbl_defaults() -> None:
    row = {"type": AssetType.ETF.value}
    apply_type_change_defaults(row, AssetType.VBL_KLASSIK)
    assert row["vbl_input_mode"] == "points"
    assert row["vbl_points"] == 0.0
    assert row["vbl_still_working"] is False
    assert row["vbl_start_age"] == 67


def test_coerce_vbl_fields() -> None:
    row: dict[str, object] = {}
    assert coerce_asset_field(row, "vbl_input_mode", "bogus") == "points"
    assert coerce_asset_field(row, "vbl_input_mode", "euro") == "euro"
    assert coerce_asset_field(row, "vbl_points", -5) == 0.0
    assert coerce_asset_field(row, "vbl_still_working", 1) is True
    assert coerce_asset_field(row, "vbl_start_age", "65") == 65


def test_type_change_updates_default_gain_rate_when_not_customised() -> None:
    # Row currently ETF with ETF's default rate -> switching to CASH should
    # adopt CASH's default (the user had not customised it).
    row = {
        "type": AssetType.ETF.value,
        "annual_gain_rate_pct": default_gain_pct(AssetType.ETF),
    }
    apply_type_change_defaults(row, AssetType.CASH)
    assert row["annual_gain_rate_pct"] == default_gain_pct(AssetType.CASH)


def test_type_change_preserves_customised_gain_rate() -> None:
    row = {"type": AssetType.ETF.value, "annual_gain_rate_pct": 12.3}
    apply_type_change_defaults(row, AssetType.CASH)
    assert row["annual_gain_rate_pct"] == 12.3


def test_type_change_seeds_inheritance_fields() -> None:
    row = {"type": AssetType.ETF.value}
    apply_type_change_defaults(row, AssetType.INHERITANCE)
    assert row["inheritance_gross_amount"] == 0.0
    assert row["inheritance_age"] == 67
    assert (
        row["inheritance_relationship"] == InheritanceRelationship.KIND.value
    )


def test_coerce_clamps_bav_ages() -> None:
    assert coerce_asset_field({}, "bav_payout_end_age", 90) == 90
    assert coerce_asset_field({}, "bav_payout_end_age", -3) == 0
    assert coerce_asset_field({}, "bav_payout_end_age", None) == 85
    assert coerce_asset_field({}, "bav_retirement_age", -3) == 0


def test_coerce_unrealized_gains_clamped_to_current_value() -> None:
    row = {"current_value": 1000.0}
    assert coerce_asset_field(row, "unrealized_gains", 5000) == 1000.0
    assert coerce_asset_field(row, "unrealized_gains", -10) == 0.0


def test_coerce_invalid_enum_falls_back_to_default() -> None:
    assert (
        coerce_asset_field({}, "bav_strategy", "bogus")
        == BAVStrategy.LUMP_SUM.value
    )
    assert (
        coerce_asset_field({}, "inheritance_relationship", "bogus")
        == InheritanceRelationship.KIND.value
    )


def test_coerce_passes_through_unhandled_field() -> None:
    assert coerce_asset_field({}, "name", "My ETF") == "My ETF"


@pytest.mark.spec("CONT-02")
def test_new_asset_row_has_flat_contribution_by_default() -> None:
    assert new_asset_row()["monthly_contribution_growth_pct"] == 0.0


def test_type_change_seeds_contribution_growth() -> None:
    row = {"type": AssetType.ETF.value}
    apply_type_change_defaults(row, AssetType.CASH)
    assert row["monthly_contribution_growth_pct"] == 0.0


@pytest.mark.spec("CONT-04")
def test_coerce_contribution_growth_accepts_negative_above_floor() -> None:
    assert (
        coerce_asset_field({}, "monthly_contribution_growth_pct", -2.5) == -2.5
    )
    assert coerce_asset_field({}, "monthly_contribution_growth_pct", "") == 0.0
    # The engine rejects rates at or below -100%, so the UI clamps just above.
    assert (
        coerce_asset_field({}, "monthly_contribution_growth_pct", -250)
        == MIN_ANNUAL_RATE_PCT
    )


def test_new_asset_row_includes_investment_defaults() -> None:
    row = new_asset_row()
    assert row["investment_kind"] == InvestmentKind.ONE_TIME.value
    assert row["investment_amount"] == 0.0
    assert row["investment_age"] == 67


def test_type_change_seeds_investment_defaults() -> None:
    row = {"type": AssetType.ETF.value}
    apply_type_change_defaults(row, AssetType.INVESTMENT)
    assert row["investment_kind"] == InvestmentKind.ONE_TIME.value
    assert row["investment_amount"] == 0.0
    assert row["investment_age"] == 67
    assert row["investment_interest_rate_pct"] > 0
    assert row["investment_monthly_payment"] > 0


def test_coerce_investment_fields() -> None:
    row: dict[str, object] = {}
    assert (
        coerce_asset_field(row, "investment_kind", "bogus")
        == InvestmentKind.ONE_TIME.value
    )
    assert (
        coerce_asset_field(row, "investment_kind", "long_term")
        == InvestmentKind.LONG_TERM.value
    )
    assert coerce_asset_field(row, "investment_amount", -5) == 0.0
    assert coerce_asset_field(row, "investment_age", "55") == 55
    assert coerce_asset_field(row, "investment_interest_rate_pct", -1) == 0.0
    assert (
        coerce_asset_field(row, "investment_monthly_payment", "800") == 800.0
    )


def test_coerce_notgroschen_fields() -> None:
    row: dict[str, object] = {}
    assert coerce_asset_field(row, "notgroschen", 1) is True
    assert coerce_asset_field(row, "notgroschen_keep_inflation", 1) is True
    assert coerce_asset_field(row, "notgroschen_keep_inflation", 0) is False
    assert coerce_asset_field(row, "notgroschen_inflation_rate_pct", -3) == 0.0
    assert (
        coerce_asset_field(row, "notgroschen_inflation_rate_pct", 2.5) == 2.5
    )
    assert coerce_asset_field(row, "notgroschen_target", -3) == 0.0
    assert coerce_asset_field(row, "notgroschen_target", "9000") == 9_000.0


@pytest.mark.spec("NOTG-08")
def test_rows_saved_before_the_buffer_amount_existed_keep_their_cash() -> None:
    old = default_asset_rows()[1] | {"current_value": 8_000.0}
    del old["notgroschen_target"]

    (row,) = load_asset_rows({"assets": [old]})

    assert row["notgroschen_target"] == 8_000.0
    assert asset_from_row(row).notgroschen_target == 8_000.0


@pytest.mark.spec("NOTG-08")
@pytest.mark.parametrize(
    "changes",
    [{"notgroschen": False}, {"type": AssetType.ETF.value}],
)
def test_an_old_row_without_a_buffer_gets_no_amount(
    changes: dict[str, object],
) -> None:
    old = default_asset_rows()[1] | changes
    del old["notgroschen_target"]

    (row,) = load_asset_rows({"assets": [old]})

    assert row["notgroschen_target"] == 0.0


@pytest.mark.parametrize("saved", [0, 0.0, None, ""])
@pytest.mark.spec("NOTG-08")
def test_a_saved_buffer_amount_of_zero_stays_zero(saved: object) -> None:
    old = default_asset_rows()[1] | {"notgroschen_target": saved}

    (row,) = load_asset_rows({"assets": [old]})

    assert row["notgroschen_target"] == 0.0


@pytest.mark.spec("NOTG-08")
def test_an_emptied_buffer_amount_is_zero() -> None:
    row = default_asset_rows()[1]

    row["notgroschen_target"] = coerce_asset_field(
        row, "notgroschen_target", None
    )

    assert normalize_asset_row(row)["notgroschen_target"] == 0.0
    assert asset_from_row(row).notgroschen_target == 0.0


@pytest.mark.spec("SCEN-02")
def test_the_buffer_amount_has_a_scenario_value() -> None:
    row = default_asset_rows()[1] | {
        "notgroschen_target": 4_000.0,
        "scenario": {"notgroschen_target": 6_000.0},
    }

    asset = asset_from_row(normalize_asset_row(row))

    assert asset.notgroschen_target == 4_000.0
    assert with_scenario(asset).notgroschen_target == 6_000.0


@pytest.mark.spec("AVD-06")
def test_rows_saved_before_the_depot_existed_load_unchanged() -> None:
    old = [
        {
            key: value
            for key, value in row.items()
            if not key.startswith("avd_")
        }
        for row in default_asset_rows()
    ]

    loaded = load_asset_rows({"assets": old})

    assert [
        {k: v for k, v in row.items() if k in old_row}
        for row, old_row in zip(loaded, old, strict=True)
    ] == old
    assert [asset_from_row(row) for row in loaded] == [
        asset_from_row(row) for row in old
    ]


def test_depot_row_round_trips_into_an_asset() -> None:
    row = new_asset_row()
    apply_type_change_defaults(row, AssetType.ALTERSVORSORGEDEPOT)
    row |= {
        "type": AssetType.ALTERSVORSORGEDEPOT.value,
        "current_value": 1_000.0,
        "unrealized_gains": 500.0,
        "avd_children": 2,
        "avd_payout_option": "lump_sum",
        "avd_lump_sum_ratio_pct": 20.0,
        "avd_payout_start_age": 70,
        "avd_contribute_after_retirement": True,
    }

    asset = asset_from_row(normalize_asset_row(row))

    assert asset.effective_annual_gain_rate() == pytest.approx(0.06)
    assert asset.effective_cost_basis() == 1_000
    assert asset.avd_children == 2
    # Without an age the children count, instead of being dropped silently.
    assert asset.avd_child_benefit_end_age is None
    assert asset.avd_payout_option == DepotPayoutOption.LUMP_SUM
    assert asset.avd_lump_sum_ratio == pytest.approx(0.2)
    assert asset.avd_payout_start_age == 70
    assert asset.avd_payout_end_age == 85
    assert asset.avd_contribute_after_retirement is True


@pytest.mark.spec("AVD-07")
def test_depot_row_saved_before_the_switch_loads_as_off() -> None:
    row = new_asset_row() | {"type": AssetType.ALTERSVORSORGEDEPOT.value}
    del row["avd_contribute_after_retirement"]

    (loaded,) = load_asset_rows({"assets": [row]})

    assert loaded["avd_contribute_after_retirement"] is False
    assert asset_from_row(loaded).avd_contribute_after_retirement is False


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("avd_payout_start_age", 60, 65),
        ("avd_payout_start_age", 72, 70),
        ("avd_payout_end_age", 80, 85),
        ("avd_lump_sum_ratio_pct", 50, 30),
        ("avd_children", -1, 0),
        ("avd_children", None, 0),
        ("avd_child_benefit_end_age", None, ""),
        ("avd_payout_option", "weekly", "monthly"),
        ("avd_contribute_after_retirement", True, True),
        ("avd_contribute_after_retirement", None, False),
        ("avd_contribute_after_retirement", "maybe", False),
        ("avd_contribute_after_retirement", 7, False),
    ],
)
@pytest.mark.spec("AVD-07", "FCST-04")
def test_depot_fields_are_clamped_to_the_legal_limits(
    field: str, value: object, expected: object
) -> None:
    assert coerce_asset_field(new_asset_row(), field, value) == expected


@pytest.mark.spec("SCEN-05")
def test_states_with_the_old_bounds_load_without_scenario_values() -> None:
    row = new_asset_row()
    del row["scenario"]
    state = {
        "assets": [
            row
            | {
                "annual_gain_rate_lower_pct": 1.0,
                "annual_gain_rate_upper_pct": 9.0,
            }
        ],
        "profile": {
            "average_inflation_rate_pct": 2.5,
            "average_inflation_rate_lower_pct": 1.0,
            "average_inflation_rate_upper_pct": 4.0,
        },
        "withdrawal": {
            "state_pension_adjustment_rate_pct": 1.5,
            "state_pension_adjustment_rate_lower_pct": 0.5,
        },
    }

    assets = load_asset_rows(state)
    assert assets == [new_asset_row()]
    assert assets[0]["scenario"] == {}
    assert load_profile_state(state) == default_profile_state() | {
        "average_inflation_rate_pct": 2.5
    }
    assert load_withdrawal_state(state) == default_withdrawal_state() | {
        "state_pension_adjustment_rate_pct": 1.5
    }
    assert default_profile_state()["scenario"] == {}
    assert default_withdrawal_state()["scenario"] == {}


@pytest.mark.spec("SCEN-05")
def test_old_relative_sliders_load_as_scenario_values() -> None:
    row = new_asset_row() | {"annual_gain_rate_pct": 6.0}
    del row["scenario"]
    state = {
        "assets": [
            row | {"annual_gain_rate_slider": 0.5},
            row | {"annual_gain_rate_slider": 0.0},
        ],
        "profile": {
            "average_inflation_rate_pct": 2.0,
            "average_inflation_rate_slider": -0.25,
        },
        "withdrawal": {
            "state_pension_adjustment_rate_pct": 1.0,
            "state_pension_adjustment_rate_slider": 1.0,
        },
    }

    first, second = load_asset_rows(state)

    assert first["scenario"] == {"annual_gain_rate_pct": 9.0}
    assert second["scenario"] == {}
    assert load_profile_state(state)["scenario"] == {
        "average_inflation_rate_pct": 1.5
    }
    assert load_withdrawal_state(state)["scenario"] == {
        "state_pension_adjustment_rate_pct": 2.0
    }
    assert asset_from_row(first).scenario == {"annual_gain_rate": 0.09}


@pytest.mark.spec("FCST-03", "FCST-07")
def test_inactive_row_keeps_its_values_for_the_reactivation() -> None:
    row = default_asset_rows()[0] | {"current_value": 5_000.0}
    off = row | {"active": False}

    (loaded,) = load_asset_rows(json.loads(json.dumps({"assets": [off]})))

    assert loaded == off
    assert not asset_from_row(loaded).active
    assert asset_from_row(loaded | {"active": True}) == asset_from_row(row)


@pytest.mark.spec("SCEN-01")
def test_scenario_values_round_trip_through_json() -> None:
    state = {
        "assets": [
            new_asset_row()
            | {
                "current_value": 1_000.0,
                "scenario": {
                    "annual_gain_rate_pct": 7.5,
                    "current_value": 1_500.0,
                },
            }
        ],
        "profile": default_profile_state()
        | {"scenario": {"retirement_age": 60}},
        "withdrawal": default_withdrawal_state()
        | {"scenario": {"state_pension_start_age": 65}},
    }

    loaded = json.loads(json.dumps(state))

    assert load_asset_rows(loaded) == state["assets"]
    assert load_profile_state(loaded) == state["profile"]
    assert load_withdrawal_state(loaded) == state["withdrawal"]
    # The unrealized gains stay, so the cost basis follows the value.
    assert asset_from_row(state["assets"][0]).scenario == {
        "current_value": 1_500.0,
        "initial_cost_basis": 1_500.0,
        "annual_gain_rate": 0.075,
    }


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, {}),
        ("", {}),
        ({"retirement_age": "61"}, {"retirement_age": 61}),
        ({"current_value": 3}, {"current_value": 3.0}),
        ({"name": 3, "unknown": 1.0}, {}),
    ],
)
@pytest.mark.spec("SCEN-04")
def test_stored_scenario_values_are_coerced(
    value: object, expected: dict[str, float]
) -> None:
    assert coerce_scenario(value, "scenario") == expected


@pytest.mark.parametrize(
    "value",
    [["x"], {"current_value": "abc"}, {"current_value": True}],
)
@pytest.mark.spec("SCEN-04")
def test_a_scenario_that_is_not_numbers_is_refused(value: object) -> None:
    with pytest.raises(ValueError, match="scenario"):
        coerce_asset_field(new_asset_row(), "scenario", value)


@pytest.mark.spec("SCEN-05")
def test_type_change_drops_the_scenario_values() -> None:
    row = new_asset_row() | {"scenario": {"annual_gain_rate_pct": 7.0}}
    apply_type_change_defaults(row, AssetType.BAV)
    assert row["scenario"] == {}


def test_inactive_row_has_no_scenario_values() -> None:
    row = new_asset_row() | {
        "active": False,
        "scenario": {"annual_gain_rate_pct": 7.0},
    }
    assert asset_from_row(row).scenario == {}


@pytest.mark.spec("SCEN-02")
def test_tile_scenarios_become_domain_scenarios() -> None:
    profile = default_profile_state() | {
        "scenario": {
            "retirement_age": 62,
            "monthly_withdrawal": 1_200.0,
            "average_inflation_rate_pct": 3.0,
        }
    }
    withdrawal = default_withdrawal_state() | {
        "scenario": {
            "annual_income": 60_000.0,
            "state_pension_start_age": 65,
            "state_pension_adjustment_rate_pct": 2.0,
        }
    }

    user, _, plan = forecast_inputs([], profile, withdrawal)
    plain_user, _, plain_plan = forecast_inputs(
        [],
        profile | {"scenario": {}},
        withdrawal | {"scenario": {}},
    )

    assert plain_user.scenario == {}
    assert plain_plan.scenario == {}
    assert plain_plan.state_pension is not None
    assert plain_plan.state_pension.scenario == {}
    assert user.scenario == {
        "retirement_age": 62,
        "average_inflation_rate": 0.03,
    }
    assert plan.scenario == {"monthly_withdrawal": 1_200.0}
    assert plan.state_pension is not None
    assert set(plan.state_pension.scenario) == {
        "monthly_growth_per_working_year",
        "annual_income",
        "start_age",
        "adjustment_rate",
    }
    assert plan.state_pension.scenario["annual_income"] == 60_000.0
    assert plan.state_pension.scenario["start_age"] == 65
    assert user.retirement_age == plain_user.retirement_age


@pytest.mark.spec("JOB-08")
def test_new_part_time_income_row_is_valid() -> None:
    row = new_asset_row()
    apply_type_change_defaults(row, AssetType.PART_TIME_INCOME)
    row["type"] = AssetType.PART_TIME_INCOME.value

    asset = asset_from_row(row)

    assert (asset.job_start_age, asset.job_end_age) == (60, 67)
    assert asset.job_gross_monthly_income == 0.0
    etf = asset_from_row(new_asset_row() | {"name": "ETF"})
    forecast_wealth(UserProfile(current_age_years=30), [etf, asset])


@pytest.mark.spec("JOB-08")
def test_part_time_income_survives_saving_and_loading() -> None:
    row = new_asset_row() | {
        "name": "Tutoring",
        "type": AssetType.PART_TIME_INCOME.value,
        "job_start_age": 0,
        "job_end_age": 64,
        "job_gross_monthly_income": 850.5,
    }

    (loaded,) = load_asset_rows(json.loads(json.dumps({"assets": [row]})))

    assert loaded == row
    asset = asset_from_row(loaded)
    assert asset.asset_type == AssetType.PART_TIME_INCOME
    assert (asset.job_start_age, asset.job_end_age) == (0, 64)
    assert asset.job_gross_monthly_income == 850.5
    assert asset_from_row(row | {"active": False}).active is False


@pytest.mark.spec("JOB-08")
def test_state_from_before_part_time_income_gives_the_same_assets() -> None:
    old_rows = [
        {key: value for key, value in row.items() if key[:4] != "job_"}
        for row in default_asset_rows()
    ]

    loaded = load_asset_rows({"assets": old_rows})

    assert [asset_from_row(row) for row in loaded] == [
        asset_from_row(row) for row in default_asset_rows()
    ]


@pytest.mark.parametrize(
    ("field", "value", "stored"),
    [
        ("job_start_age", 62, 62),
        ("job_start_age", -3, 0),
        ("job_start_age", None, 60),
        ("job_end_age", None, 67),
        ("job_gross_monthly_income", 750, 750.0),
        ("job_gross_monthly_income", -5, 0.0),
        ("job_gross_monthly_income", "", 0.0),
    ],
)
def test_part_time_income_fields_are_coerced(
    field: str, value: object, stored: float
) -> None:
    assert coerce_asset_field(new_asset_row(), field, value) == stored


@pytest.mark.parametrize("value", ["much", float("nan")])
def test_damaged_part_time_income_is_refused(value: object) -> None:
    row = new_asset_row() | {"job_gross_monthly_income": value}
    with pytest.raises(ValueError, match=r"assets\.job_gross_monthly_income"):
        normalize_asset_row(row)


def _saved_before_the_tax_calculation() -> dict[str, Any]:
    """Return a state as version 0.11 and earlier saved it."""
    row = new_asset_row()
    del row["job_gross_monthly_income"]
    rates = {
        "vbl_tax_rate_pct": 12.0,
        "avd_marginal_tax_rate_pct": 42.0,
        "avd_payout_tax_rate_pct": 18.0,
        "avd_lump_sum_tax_rate_pct": 30.0,
    }
    kinds = [
        AssetType.VBL_KLASSIK,
        AssetType.ALTERSVORSORGEDEPOT,
        AssetType.PART_TIME_INCOME,
    ]
    profile = default_profile_state()
    for name in ("filing_status", "partner_income", "has_children"):
        del profile[name]
    return {
        "assets": [
            row
            | rates
            | {
                "name": kind.value,
                "type": kind.value,
                "vbl_points": 100.0,
                "job_monthly_income": 2_000.0,
                "scenario": {name: value + 1 for name, value in rates.items()}
                | {"job_monthly_income": 500.0, "job_start_age": 61},
            }
            for kind in kinds
        ],
        "profile": profile,
        "withdrawal": default_withdrawal_state(),
    }


@pytest.mark.spec("SAVE-03", "JOB-09")
def test_a_state_from_before_the_tax_calculation_loads() -> None:
    state = json.loads(json.dumps(_saved_before_the_tax_calculation()))

    rows = load_asset_rows(state)
    profile = load_profile_state(state)

    assert set(rows[0]) == set(new_asset_row())
    assert "job_monthly_income" not in json.dumps(rows)
    assert "tax" not in json.dumps(rows)
    assert (profile["filing_status"], profile["partner_income"]) == (
        "single",
        0.0,
    )
    assert profile["has_children"] is True
    # Worked out by hand with the tariff of 2026: gross 2,882.30 EUR leave
    # 2,000 EUR. 500 EUR after 3.6% are a mini-job of 518.67 EUR.
    job = rows[2]
    gross = job["job_gross_monthly_income"]
    paid = gross * (0.093 + 0.013 + 0.0875 + 0.018)
    deductible = gross * (0.093 + 0.084 + 0.018)
    z = (12 * (gross - deductible) - 1_230 - 36 - 17_799) / 10_000
    tax = (173.10 * z + 2_397) * z + 1_034.87
    assert z > 0
    assert gross - paid - tax / 12 == pytest.approx(2_000, abs=0.01)
    assert job["scenario"] == {
        "job_gross_monthly_income": 518.67,
        "job_start_age": 61,
    }
    user, assets, plan = forecast_inputs(
        [*rows, new_asset_row()],
        profile | {"end_age": 90},
        load_withdrawal_state(state),
    )
    forecast_wealth(user, assets, plan)


@pytest.mark.spec("SAVE-03", "JOB-09")
def test_the_net_income_is_converted_only_once() -> None:
    first = load_asset_rows(_saved_before_the_tax_calculation())
    saved = json.loads(json.dumps({"assets": first}))
    assert load_asset_rows(saved) == first
    # A new amount wins over an old one that is still there.
    both = {"job_monthly_income": 900.0, "job_gross_monthly_income": 700.0}
    row = normalize_asset_row(new_asset_row() | both)
    assert row["job_gross_monthly_income"] == 700.0


@pytest.mark.spec("SAVE-03", "UI-09")
def test_damaged_tax_inputs_do_not_reach_the_forecast() -> None:
    profile = default_profile_state() | {
        "filing_status": "divorced",
        "partner_income": -5,
        "has_children": None,
    }
    loaded = load_profile_state({"profile": profile})
    assert loaded["filing_status"] == "single"
    assert loaded["partner_income"] == 0
    assert loaded["has_children"] is True
    with pytest.raises(ValueError, match=r"profile\.partner_income"):
        load_profile_state({"profile": {"partner_income": "much"}})


def test_a_negative_saved_buffer_amount_loads_as_zero() -> None:
    """A hand-edited profile must not fail the engine validation."""
    row = normalize_asset_row({"notgroschen_target": -5})

    assert row["notgroschen_target"] == 0.0


def _old_bav_row(strategy: str, **fields: object) -> dict[str, object]:
    """Return a bAV row as version 0.11 and earlier saved it."""
    row = new_asset_row()
    del row["bav_payout_end_age"]
    return (
        row
        | {
            "name": "Company pension",
            "type": AssetType.BAV.value,
            "current_value": 40_000.0,
            "unrealized_gains": 5_000.0,
            "annual_gain_rate_pct": 2.5,
            "monthly_contribution": 120.0,
            "bav_strategy": strategy,
            "bav_retirement_age": 66,
            "bav_transfer_etf_ratio_pct": 75.0,
            "scenario": {
                "annual_gain_rate_pct": 3.0,
                "bav_transfer_etf_ratio_pct": 20.0,
            },
        }
        | fields
    )


@pytest.mark.parametrize(
    ("strategy", "option"),
    [("transfer", BAVStrategy.LUMP_SUM), ("income", BAVStrategy.MONTHLY)],
)
@pytest.mark.spec("BAV-10")
def test_an_old_bav_row_loads_with_the_matching_payout(
    strategy: str, option: BAVStrategy
) -> None:
    old = _old_bav_row(strategy)
    (row,) = load_asset_rows(json.loads(json.dumps({"assets": [old]})))

    assert row["bav_strategy"] == option.value
    assert row["bav_payout_end_age"] == 85
    # Only the ETF share and its scenario value are gone.
    assert set(old) - set(row) == {"bav_transfer_etf_ratio_pct"}
    changed = {key for key in row if row[key] != old.get(key)}
    assert changed == {"bav_strategy", "bav_payout_end_age", "scenario"}
    assert row["scenario"] == {"annual_gain_rate_pct": 3.0}
    # Loading the new state again changes nothing.
    assert load_asset_rows({"assets": [row]}) == [row]
    asset = asset_from_row(row)
    assert (asset.bav_strategy, asset.bav_payout_end_age) == (option, 85)
    forecast_wealth(UserProfile(current_age_years=40), [asset])


@pytest.mark.parametrize(
    ("fields", "end_age"),
    [
        ({"bav_retirement_age": 84}, 85),
        ({"bav_retirement_age": 85}, 86),
        ({"bav_retirement_age": 92}, 93),
        # The scenario of the old state must stay valid, too.
        (
            {
                "bav_retirement_age": 80,
                "scenario": {"bav_retirement_age": 88},
            },
            89,
        ),
        ({"bav_retirement_age": 85, "bav_payout_end_age": 90}, 90),
        ({"bav_retirement_age": ""}, 85),
    ],
)
@pytest.mark.parametrize("age", [40, 88])
@pytest.mark.spec("BAV-10")
def test_an_old_bav_row_always_gives_a_forecast(
    fields: dict[str, object], end_age: int, age: int
) -> None:
    (row,) = load_asset_rows({"assets": [_old_bav_row("income", **fields)]})

    assert row["bav_payout_end_age"] == end_age
    user = UserProfile(current_age_years=age, end_age=100)
    df = forecast_wealth(user, [asset_from_row(row)])
    assert df["Company pension"].iloc[-1] == 0


@pytest.mark.spec("BAV-07")
def test_the_gains_of_a_bav_make_no_scenario() -> None:
    row = _old_bav_row("transfer", scenario={"unrealized_gains": 9_000.0})
    assert asset_from_row(normalize_asset_row(row)).scenario == {}
