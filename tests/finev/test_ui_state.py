"""Unit tests for asset-row editing logic extracted from the UI closure."""

from __future__ import annotations

import json

import pytest

from finev.forecast import forecast_wealth
from finev.models import (
    AssetType,
    BAVStrategy,
    DepotPayoutOption,
    InheritanceRelationship,
    InvestmentKind,
    UserProfile,
)
from finev.ui_config import ColorScheme
from finev.ui_state import (
    MIN_ANNUAL_RATE_PCT,
    apply_type_change_defaults,
    asset_from_row,
    coerce_asset_field,
    default_asset_rows,
    default_gain_pct,
    default_profile_state,
    default_withdrawal_state,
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
    assert row["vbl_tax_rate_pct"] == ""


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
    assert coerce_asset_field(row, "vbl_tax_rate_pct", "") == ""
    assert coerce_asset_field(row, "vbl_tax_rate_pct", 150) == 100.0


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


def test_coerce_clamps_etf_ratio_and_ages() -> None:
    assert coerce_asset_field({}, "bav_transfer_etf_ratio_pct", 150) == 100.0
    assert coerce_asset_field({}, "bav_transfer_etf_ratio_pct", -5) == 0.0
    assert coerce_asset_field({}, "bav_retirement_age", -3) == 0


def test_coerce_unrealized_gains_clamped_to_current_value() -> None:
    row = {"current_value": 1000.0}
    assert coerce_asset_field(row, "unrealized_gains", 5000) == 1000.0
    assert coerce_asset_field(row, "unrealized_gains", -10) == 0.0


def test_coerce_invalid_enum_falls_back_to_default() -> None:
    assert (
        coerce_asset_field({}, "bav_strategy", "bogus")
        == BAVStrategy.TRANSFER.value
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
        "avd_marginal_tax_rate_pct": 42.0,
        "avd_payout_option": "lump_sum",
        "avd_lump_sum_ratio_pct": 20.0,
        "avd_payout_start_age": 70,
        "avd_payout_tax_rate_pct": 0.0,
        "avd_contribute_after_retirement": True,
    }

    asset = asset_from_row(normalize_asset_row(row))

    assert asset.effective_annual_gain_rate() == pytest.approx(0.06)
    assert asset.effective_cost_basis() == 1_000
    assert asset.avd_children == 2
    # Without an age the children count, instead of being dropped silently.
    assert asset.avd_child_benefit_end_age is None
    assert asset.avd_marginal_tax_rate == pytest.approx(0.42)
    assert asset.avd_payout_option == DepotPayoutOption.LUMP_SUM
    assert asset.avd_lump_sum_ratio == pytest.approx(0.2)
    assert asset.avd_payout_start_age == 70
    assert asset.avd_payout_end_age == 85
    # An explicit 0% is kept; an empty field falls back to the config.
    assert asset.avd_payout_tax_rate == 0
    assert asset.avd_lump_sum_tax_rate is None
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
        ("avd_payout_tax_rate_pct", None, ""),
        ("avd_payout_tax_rate_pct", 100, 99),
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
def test_states_with_the_old_bounds_load_with_sliders_at_zero() -> None:
    row = new_asset_row()
    del row["annual_gain_rate_slider"]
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
    assert assets[0]["annual_gain_rate_slider"] == 0.0
    assert load_profile_state(state) == default_profile_state() | {
        "average_inflation_rate_pct": 2.5
    }
    assert load_withdrawal_state(state) == default_withdrawal_state() | {
        "state_pension_adjustment_rate_pct": 1.5
    }
    assert default_profile_state()["average_inflation_rate_slider"] == 0.0
    assert (
        default_withdrawal_state()["state_pension_adjustment_rate_slider"]
        == 0.0
    )


@pytest.mark.spec("FCST-03", "FCST-07")
def test_inactive_row_keeps_its_values_for_the_reactivation() -> None:
    row = default_asset_rows()[0] | {"current_value": 5_000.0}
    off = row | {"active": False}

    (loaded,) = load_asset_rows(json.loads(json.dumps({"assets": [off]})))

    assert loaded == off
    assert not asset_from_row(loaded).active
    assert asset_from_row(loaded | {"active": True}) == asset_from_row(row)


@pytest.mark.spec("SCEN-01")
def test_sliders_round_trip_through_json() -> None:
    state = {
        "assets": [new_asset_row() | {"annual_gain_rate_slider": 0.5}],
        "profile": default_profile_state()
        | {"average_inflation_rate_slider": -0.25},
        "withdrawal": default_withdrawal_state()
        | {"state_pension_adjustment_rate_slider": 1.0},
    }

    loaded = json.loads(json.dumps(state))

    assert load_asset_rows(loaded) == state["assets"]
    assert load_profile_state(loaded) == state["profile"]
    assert load_withdrawal_state(loaded) == state["withdrawal"]
    assert asset_from_row(state["assets"][0]).annual_gain_rate_slider == 0.5


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, 0.0), ("", 0.0), (0.4, 0.4), (3, 1.0), (-7, -1.0)],
)
def test_a_slider_is_clamped_and_empty_means_zero(
    value: object, expected: float
) -> None:
    row = new_asset_row()
    assert coerce_asset_field(row, "annual_gain_rate_slider", value) == (
        expected
    )


@pytest.mark.spec("SCEN-04")
def test_a_slider_that_is_not_a_number_is_refused() -> None:
    with pytest.raises(ValueError, match="annual_gain_rate_slider"):
        coerce_asset_field(new_asset_row(), "annual_gain_rate_slider", "abc")


@pytest.mark.spec("SCEN-05")
def test_type_change_resets_the_slider_of_a_replaced_default() -> None:
    row = new_asset_row() | {"annual_gain_rate_slider": 0.5}
    apply_type_change_defaults(row, AssetType.BAV)
    assert row["annual_gain_rate_pct"] == 2.0
    assert row["annual_gain_rate_slider"] == 0.0


@pytest.mark.parametrize(
    ("rate", "new_type"),
    [(5.0, AssetType.BAV), (6.0, AssetType.ALTERSVORSORGEDEPOT)],
)
def test_type_change_keeps_the_slider_of_an_unchanged_rate(
    rate: float, new_type: AssetType
) -> None:
    row = new_asset_row() | {
        "annual_gain_rate_pct": rate,
        "annual_gain_rate_slider": 0.5,
    }
    apply_type_change_defaults(row, new_type)
    assert row["annual_gain_rate_pct"] == rate
    assert row["annual_gain_rate_slider"] == 0.5


@pytest.mark.spec("JOB-08")
def test_new_part_time_income_row_is_valid() -> None:
    row = new_asset_row()
    apply_type_change_defaults(row, AssetType.PART_TIME_INCOME)
    row["type"] = AssetType.PART_TIME_INCOME.value

    asset = asset_from_row(row)

    assert (asset.job_start_age, asset.job_end_age) == (60, 67)
    assert asset.job_monthly_income == 0.0
    etf = asset_from_row(new_asset_row() | {"name": "ETF"})
    forecast_wealth(UserProfile(current_age_years=30), [etf, asset])


@pytest.mark.spec("JOB-08")
def test_part_time_income_survives_saving_and_loading() -> None:
    row = new_asset_row() | {
        "name": "Tutoring",
        "type": AssetType.PART_TIME_INCOME.value,
        "job_start_age": 0,
        "job_end_age": 64,
        "job_monthly_income": 850.5,
    }

    (loaded,) = load_asset_rows(json.loads(json.dumps({"assets": [row]})))

    assert loaded == row
    asset = asset_from_row(loaded)
    assert asset.asset_type == AssetType.PART_TIME_INCOME
    assert (asset.job_start_age, asset.job_end_age) == (0, 64)
    assert asset.job_monthly_income == 850.5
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
        ("job_monthly_income", 750, 750.0),
        ("job_monthly_income", -5, 0.0),
        ("job_monthly_income", "", 0.0),
    ],
)
def test_part_time_income_fields_are_coerced(
    field: str, value: object, stored: float
) -> None:
    assert coerce_asset_field(new_asset_row(), field, value) == stored


@pytest.mark.parametrize("value", ["much", float("nan")])
def test_damaged_part_time_income_is_refused(value: object) -> None:
    row = new_asset_row() | {"job_monthly_income": value}
    with pytest.raises(ValueError, match=r"assets\.job_monthly_income"):
        normalize_asset_row(row)
